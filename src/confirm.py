"""交互确认：安装、仓库外操作、审核门（异步）。

规则（spec/01-product.md §4 D-14 / spec/03-requirements.md §7 FR-28）：
- `--yes` 直接放行，但记录 confirm_auto；
- `--no-input` 或 stdin 非 TTY 一律拒绝，记录 confirm_denied；
- 默认是 N（防手滑）。

对外接口：
- Confirmer(auto_yes=..., no_input=...).confirm(action, detail="", risk="", default=False) -> bool（async）

交互读取 stdin 是阻塞操作，放进线程池执行，避免等待用户输入时卡住事件循环。
"""

from __future__ import annotations

import asyncio
import sys
from typing import Callable, TextIO

LogFn = Callable[..., None]


class Confirmer:
    def __init__(
        self,
        *,
        auto_yes: bool = False,
        no_input: bool = False,
        is_tty: bool | None = None,
        input_fn: Callable[[str], str] | None = None,
        output: TextIO | None = None,
        log_event: LogFn | None = None,
    ) -> None:
        self.auto_yes = auto_yes
        self.no_input = no_input
        self._is_tty = is_tty
        self._input = input_fn or input
        self._output = output or sys.stderr
        self._log_event = log_event

    def _emit(self, event: str, **data: object) -> None:
        """兼容两种日志回调：EventLogger.event(event, data=...) 与普通函数。"""
        if self._log_event is not None:
            try:
                self._log_event(event, data=dict(data))
            except TypeError:
                self._log_event(event, **data)

    async def confirm(
        self,
        action: str,
        *,
        detail: str = "",
        risk: str = "",
        default: bool = False,
    ) -> bool:
        """三态决策：自动批准 > 非交互拒绝 > 交互询问（默认 N）。"""
        self._emit("confirm_request", action=action, detail=detail, risk=risk, default=default)
        if self.auto_yes:
            self._emit("confirm_auto", action=action)
            return True
        tty = self._is_tty if self._is_tty is not None else sys.stdin.isatty()
        if self.no_input or not tty:
            reason = "--no-input" if self.no_input else "非交互环境"
            self._emit("confirm_denied", action=action, reason=reason)
            return False

        prompt = f"\n[需要确认] {action}\n"
        if detail:
            prompt += f"{detail}\n"
        if risk:
            prompt += f"风险：{risk}\n"
        prompt += "继续执行？[y/N] "
        # input() 阻塞；放到线程里等用户，事件循环仍可处理其他协程/取消。
        answer = await asyncio.to_thread(self._read, prompt)
        approved = answer in {"y", "yes"}
        self._emit("confirm_result", action=action, approved=approved)
        return approved

    def _read(self, prompt: str) -> str:
        return (self._input(prompt) or "").strip().lower()


__all__ = ["Confirmer"]