"""工具调用参数检查：在 handler 执行前按 JSON Schema 校验 arguments。

功能简介：
- 解析模型给出的 arguments（JSON 字符串 / dict / None）；
- 校验必填字段、字段类型、枚举值与未声明的多余字段；
- 校验失败抛 ToolArgumentError，由 ToolExecutor 转成错误文本回给模型。

对外接口：
- ToolArgumentChecker().check(name, schema, arguments) -> dict[str, Any]
- ToolArgumentError

为什么放在 handler 之前：模型经常漏参数、传错类型或编造字段。不先检查，
错误会从 handler 内部冒出来，甚至产生副作用后才失败；统一在这里拦住，
模型拿到的是「哪个字段错了」，下一轮可以自行修正。
"""

from __future__ import annotations

import json
from typing import Any, Callable

# JSON Schema type -> 判定函数。integer 单独排除 bool，因为 Python 里 bool 是 int 子类。
_TYPE_CHECKS: dict[str, Callable[[Any], bool]] = {
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "array": lambda value: isinstance(value, list),
    "object": lambda value: isinstance(value, dict),
    "null": lambda value: value is None,
}


class ToolArgumentError(ValueError):
    """工具参数不合法；消息会直接回给模型，所以要写清哪个字段错了。"""


class ToolArgumentChecker:
    def check(self, name: str, schema: dict[str, Any], arguments: Any) -> dict[str, Any]:
        """解析并校验参数，返回可直接 **kwargs 调 handler 的字典。

        参数不合法时抛 ToolArgumentError；不会修改传入的 arguments。
        """
        data = self._parse(arguments)
        properties: dict[str, Any] = schema.get("properties") or {}
        required: list[str] = schema.get("required") or []

        missing = [key for key in required if data.get(key) is None]
        if missing:
            raise ToolArgumentError(f"缺少必填参数：{', '.join(missing)}")

        # 内置工具的 schema 都是 additionalProperties=False：模型编造字段时
        # 直接拒绝，否则会把拼写错误悄悄吞掉（例如 path 写成 file_path）。
        if schema.get("additionalProperties") is False:
            extra = [key for key in data if key not in properties]
            if extra:
                raise ToolArgumentError(f"不支持的参数：{', '.join(extra)}")

        checked: dict[str, Any] = {}
        for key, value in data.items():
            if value is None:
                # 可选参数显式传 null 按「未传」处理，让 handler 用默认值。
                # 模型生成 null 很常见，为它多烧一轮 token 不值得。
                continue
            spec = properties.get(key)
            if spec is not None:
                self._check_value(f"{name}.{key}", value, spec)
            checked[key] = value
        return checked

    def _parse(self, arguments: Any) -> dict[str, Any]:
        if arguments is None:
            return {}
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments or "{}")
            except json.JSONDecodeError as exc:
                raise ToolArgumentError(f"工具参数不是合法 JSON（{exc}）") from exc
        if not isinstance(arguments, dict):
            raise ToolArgumentError("工具参数必须是 JSON 对象")
        return arguments

    def _check_value(self, label: str, value: Any, spec: dict[str, Any]) -> None:
        # ponytail: 只校验顶层字段；当前内置工具 schema 都是扁平的，
        # MCP 的嵌套 items/properties 接入时再加递归。
        expected = spec.get("type")
        if expected:
            types = [expected] if isinstance(expected, str) else list(expected)
            # 未知类型不拦，避免未来 MCP 工具用了新关键字时被误杀。
            known = [item for item in types if item in _TYPE_CHECKS]
            if known and not any(_TYPE_CHECKS[item](value) for item in known):
                raise ToolArgumentError(
                    f"参数 {label} 类型错误：应为 {'/'.join(types)}，收到 {self._json_type(value)}"
                )

        choices = spec.get("enum")
        if choices is not None and value not in choices:
            raise ToolArgumentError(f"参数 {label} 必须是 {choices} 之一，收到 {value!r}")

    @staticmethod
    def _json_type(value: Any) -> str:
        for name, check in _TYPE_CHECKS.items():
            if check(value):
                return name
        return type(value).__name__


__all__ = ["ToolArgumentChecker", "ToolArgumentError"]