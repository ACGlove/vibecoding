"""Shell 工具：在仓库内执行命令并捕获输出（异步）。

对外接口：
- ShellTool(guard, confirmer=None, timeout=300).run_shell(command, cwd=None, timeout=None) -> str

安全边界（D-14）：
- 命令命中安装模式（pip/npm/apt/...）先弹确认，用户拒绝则返回拒绝文本、命令不执行；
- cwd 越出仓库同样走确认；
- 用进程组 + SIGKILL 杀整棵树，避免子进程把超时命令挂在后台；
- 子进程通过 asyncio.create_subprocess_exec 启动，等待期间不阻塞事件循环。
"""

from __future__ import annotations

import asyncio
import os
import re
import signal
import time
from pathlib import Path

from src.confirm import Confirmer
from src.tool.paths import PathGuard

# 保守清单：只拦明显的包管理/提权命令，宁可多问不可静默安装。
INSTALL_PATTERNS = [
    r"\bpip3?\s+install\b",
    r"\buv\s+(pip\s+)?install\b",
    r"\bnpm\s+(install|i|add)\b",
    r"\bpnpm\s+(install|add|i)\b",
    r"\byarn\s+(add|install)\b",
    r"\bapt(-get)?\s+install\b",
    r"\bbrew\s+install\b",
    r"\bcargo\s+install\b",
    r"\bpoetry\s+add\b",
    r"\bpipx\s+install\b",
    r"(^|[;&|]\s*)sudo\b",
]
MAX_OUTPUT_CHARS = 6000


class ShellTool:
    def __init__(self, guard: PathGuard, confirmer: Confirmer | None = None, timeout: int = 300) -> None:
        self.guard = guard
        self.confirmer = confirmer
        self.timeout = timeout

    async def run_shell(self, command: str, cwd: str | None = None, timeout: int | None = None) -> str:
        if not command or not command.strip():
            raise ValueError("command 不能为空")

        # cwd 也走沙箱：跑仓库外命令可能读到不该读的东西。
        if cwd:
            workdir = await self.guard.resolve(cwd, write=True)
        else:
            workdir = self.guard.root
        if not workdir.is_dir():
            raise ValueError(f"cwd 不是目录：{workdir}")

        if self._matches_install(command):
            approved = await self._approve(command, workdir)
            if not approved:
                return "命令被拒绝：安装类操作需要用户确认，本次未执行。"

        limit = int(timeout) if timeout is not None else self.timeout
        if limit <= 0:
            limit = self.timeout
        started = time.monotonic()
        try:
            process = await asyncio.create_subprocess_exec(
                "bash",
                "-lc",
                command,
                cwd=str(workdir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,  # 独立进程组，超时可整组杀
            )
        except OSError as exc:
            return f"命令启动失败：{exc}"

        timed_out = False
        try:
            stdout_b, stderr_b = await asyncio.wait_for(process.communicate(), timeout=limit)
        except asyncio.TimeoutError:
            timed_out = True
            # 只 kill 父进程会留下孙进程继续跑，必须按进程组杀。
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except OSError:
                process.kill()
            stdout_b, stderr_b = await process.communicate()

        elapsed = time.monotonic() - started
        exit_code = -9 if timed_out else process.returncode
        stdout = stdout_b.decode("utf-8", errors="replace")
        stderr = stderr_b.decode("utf-8", errors="replace")
        parts = [f"$ {command}", f"cwd: {self.guard.relative(workdir)}", f"exit={exit_code}"]
        if timed_out:
            parts.append(f"（命令超时 {limit}s，已强制终止）")
        parts.append(f"耗时: {elapsed:.2f}s")
        parts.append(self._section("stdout", stdout))
        parts.append(self._section("stderr", stderr))
        return "\n".join(parts)

    def _matches_install(self, command: str) -> bool:
        return any(re.search(pattern, command) for pattern in INSTALL_PATTERNS)

    async def _approve(self, command: str, workdir: Path) -> bool:
        if self.confirmer is None:
            return False
        return await self.confirmer.confirm(
            "执行安装类命令",
            detail=f"命令：{command}\ncwd：{self.guard.relative(workdir)}",
            risk="会修改环境或安装第三方依赖",
        )

    def _section(self, name: str, text: str) -> str:
        # stdout/stderr 分开截断：合并截断时通常是 stdout 挤掉错误信息。
        if not text.strip():
            return f"{name}: （空）"
        if len(text) <= MAX_OUTPUT_CHARS:
            return f"{name}:\n{text}"
        return f"{name}:（已截断，保留尾部）\n...{text[-MAX_OUTPUT_CHARS:]}"


__all__ = ["ShellTool", "INSTALL_PATTERNS"]