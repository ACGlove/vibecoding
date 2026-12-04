"""工具注册表：统一 schema、维护 name -> ToolSpec、生成 OpenAI tools 定义。

功能简介：
- ToolSpec 描述一个工具（名称、说明、JSON Schema、协程 handler）；
- ToolRegistry 维护 name -> ToolSpec，生成 OpenAI tools 定义；
- 参数检查与执行在 src/agent/executor/（ToolExecutor），注册表不掺执行逻辑；
- build_builtin_registry 注册 6 个内置工具。

对外接口：
- ToolSpec / ToolRegistry.register / get / definitions / names
- build_builtin_registry(guard, confirmer=None, shell_timeout=300) -> ToolRegistry
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from src.confirm import Confirmer
from src.tool.fs import FileTools
from src.tool.paths import PathGuard
from src.tool.shell import ShellTool


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Awaitable[str]]

    def definition(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def definitions(self) -> list[dict[str, Any]]:
        return [self._tools[name].definition() for name in sorted(self._tools)]


def build_builtin_registry(
    guard: PathGuard,
    confirmer: Confirmer | None = None,
    shell_timeout: int = 300,
) -> ToolRegistry:
    """6 个内置工具；后续 load_skill 与 MCP 工具由前置层追加。

这里只做注册，真正的执行逻辑在 fs.py / shell.py；
工具描述用中文（D-13），字段名保持英文以匹配 OpenAI function schema。
"""
    files = FileTools(guard)
    shell = ShellTool(guard, confirmer, timeout=shell_timeout)
    registry = ToolRegistry()

    registry.register(
        ToolSpec(
            name="read_file",
            description="读取仓库内文本文件，返回带行号的内容。",
            parameters=_schema(
                {
                    "path": {"type": "string", "description": "相对仓库根目录的文件路径"},
                    "offset": {"type": "integer", "description": "起始行，从 1 开始", "default": 1},
                    "limit": {"type": "integer", "description": "最多读取行数", "default": 400},
                },
                ["path"],
            ),
            handler=files.read_file,
        )
    )
    registry.register(
        ToolSpec(
            name="write_file",
            description="创建或整体覆盖一个文件（父目录会自动创建）。",
            parameters=_schema(
                {
                    "path": {"type": "string", "description": "相对仓库根目录的文件路径"},
                    "content": {"type": "string", "description": "完整文件内容"},
                },
                ["path", "content"],
            ),
            handler=files.write_file,
        )
    )
    registry.register(
        ToolSpec(
            name="edit_file",
            description="精确替换文件中的一段唯一文本。old_string 必须在文件中恰好出现一次。",
            parameters=_schema(
                {
                    "path": {"type": "string", "description": "相对仓库根目录的文件路径"},
                    "old_string": {"type": "string", "description": "被替换的原文（需唯一）"},
                    "new_string": {"type": "string", "description": "替换后的文本"},
                },
                ["path", "old_string", "new_string"],
            ),
            handler=files.edit_file,
        )
    )
    registry.register(
        ToolSpec(
            name="list_dir",
            description="列出目录内容，默认两层深度。",
            parameters=_schema(
                {
                    "path": {"type": "string", "description": "相对仓库根目录的目录路径", "default": "."},
                    "depth": {"type": "integer", "description": "递归深度 1-5", "default": 2},
                },
                [],
            ),
            handler=files.list_dir,
        )
    )
    registry.register(
        ToolSpec(
            name="grep",
            description="按正则搜索文件内容，返回 文件:行号:内容。",
            parameters=_schema(
                {
                    "pattern": {"type": "string", "description": "Python 正则表达式"},
                    "include": {"type": "string", "description": "文件名 glob，如 *.py", "default": "*.py"},
                    "max_results": {"type": "integer", "description": "最多命中数", "default": 100},
                },
                ["pattern"],
            ),
            handler=files.grep,
        )
    )
    registry.register(
        ToolSpec(
            name="run_shell",
            description=(
                "在仓库内执行 shell 命令并返回输出，用于跑测试、git 状态等。"
                "安装类命令和仓库外操作会触发人工确认。"
            ),
            parameters=_schema(
                {
                    "command": {"type": "string", "description": "要执行的命令"},
                    "cwd": {"type": "string", "description": "相对仓库根目录的工作目录，默认仓库根"},
                    "timeout": {"type": "integer", "description": "超时秒数，默认取 SHELL_TIMEOUT"},
                },
                ["command"],
            ),
            handler=shell.run_shell,
        )
    )
    return registry


__all__ = [
    "ToolRegistry",
    "ToolSpec",
    "build_builtin_registry",
]