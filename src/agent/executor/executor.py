"""工具执行器：查表 → 参数检查 → 协程 handler → 错误文本 / 长度截断。

功能简介：
- ToolExecutor 从 ToolRegistry 取 ToolSpec，执行前用 ToolArgumentChecker 校验参数；
- 未知工具、参数不合法、handler 异常都交给 ToolCallRecorder 生成错误文本；
- 统一截断过长输出；永远返回文本，不向 Agent 循环抛工具异常。

对外接口：
- ToolExecutor(registry, recorder=None, checker=None)
- ToolExecutor.names() -> list[str]
- ToolExecutor.definitions() -> list[dict[str, Any]]
- ToolExecutor.execute(name, arguments=None) -> str（async，永远返回文本）
"""

from __future__ import annotations

import json
from typing import Any

from src.agent.executor.checker import ToolArgumentChecker, ToolArgumentError
from src.agent.executor.recorder import ToolCallRecorder
from src.tool import ToolRegistry
from src.tool.paths import SandboxError

# 单次工具结果上限；超出部分截断并注明原长度，避免撑爆上下文预算。
MAX_TOOL_RESULT = 20_000


class ToolExecutor:
    def __init__(
        self,
        registry: ToolRegistry,
        recorder: ToolCallRecorder | None = None,
        checker: ToolArgumentChecker | None = None,
    ) -> None:
        self.registry = registry
        self.recorder = recorder or ToolCallRecorder()
        self.checker = checker or ToolArgumentChecker()

    def names(self) -> list[str]:
        return self.registry.names()

    def definitions(self) -> list[dict[str, Any]]:
        return self.registry.definitions()

    async def execute(self, name: str, arguments: dict[str, Any] | str | None = None) -> str:
        """协程执行工具，永远返回文本（错误也返回文本）。

        这是刻意的：工具失败应作为 observation 回给模型让它自我纠正，
        而不是抛异常终止整个 agent 循环（D-14 同类思路）。
        只有 Ctrl-C 等 SystemExit/KeyboardInterrupt 才会穿透。
        工具 handler 全部是协程（文件 IO/子进程在线程池或事件循环里跑），
        这里统一 await，不让某个工具把同步阻塞漏进事件循环。
        """
        spec = self.registry.get(name)
        if spec is None:
            return self.recorder.record_failure(
                name, f"未知工具 {name}，可用工具：{', '.join(self.registry.names())}"
            )

        try:
            checked = self.checker.check(name, spec.parameters, arguments)
        except ToolArgumentError as exc:
            return self.recorder.record_failure(name, str(exc))

        try:
            result = await spec.handler(**checked)
        except (SandboxError, ValueError, OSError) as exc:
            return self.recorder.record_failure(name, str(exc))
        except TypeError as exc:
            return self.recorder.record_failure(name, f"工具参数不匹配（{exc}）")
        except Exception as exc:  # 工具内部异常不打断循环，交给模型自查
            return self.recorder.record_failure(name, f"{type(exc).__name__}: {exc}")

        self.recorder.record_success(name)
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        # 统一在 executor 截断，避免每个工具各自实现一套长度控制。
        if len(text) > MAX_TOOL_RESULT:
            text = text[:MAX_TOOL_RESULT] + f"\n...（工具输出过长，已截断，共 {len(text)} 字符）"
        return text


__all__ = ["MAX_TOOL_RESULT", "ToolExecutor"]