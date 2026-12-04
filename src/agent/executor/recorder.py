"""工具调用失败记录：统计连续失败次数并生成回给模型的错误文本。

功能简介：
- 按工具名统计「连续失败次数」，某工具成功一次即清零；
- 统一给失败补上 `错误：` 前缀；连续失败时追加次数，达到上限后提示模型停止重试；
- 只负责计数与文案，不决定是否继续执行（是否换参数/换工具由模型决定）。

对外接口：
- ToolCallRecorder(max_retries=3).failure_count(tool) -> int
- ToolCallRecorder(max_retries=3).record_success(tool) -> None
- ToolCallRecorder(max_retries=3).record_failure(tool, detail) -> str
"""

from __future__ import annotations


class ToolCallRecorder:
    def __init__(self, max_retries: int = 3) -> None:
        self.max_retries = max(1, max_retries)
        self._failures: dict[str, int] = {}

    def failure_count(self, tool: str) -> int:
        return self._failures.get(tool, 0)

    def record_success(self, tool: str) -> None:
        # 成功说明当前参数已走通，旧失败不应再影响后续提示。
        self._failures.pop(tool, None)

    def record_failure(self, tool: str, detail: str) -> str:
        """累加连续失败次数，返回可直接回填给模型的错误文本。

        detail 是具体原因（未知工具、参数错误、handler 异常等），
        这里不关心来源，只负责让模型看清「错了几次、该不该继续试」。
        """
        count = self._failures.get(tool, 0) + 1
        self._failures[tool] = count
        message = f"错误：{detail}"
        if count == 1:
            return message
        if count < self.max_retries:
            return f"{message}（工具 {tool} 连续失败 {count} 次）"
        return (
            f"{message}（工具 {tool} 连续失败 {count} 次，已达重试上限 {self.max_retries} 次；"
            "请停止重复相同调用，检查参数或换用其他工具）"
        )


__all__ = ["ToolCallRecorder"]