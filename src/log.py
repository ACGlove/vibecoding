"""结构化日志：JSONL 落盘 + 控制台摘要 + 脱敏。

事件格式见 spec/04-interfaces.md §9.5：每行一个 JSON 对象，
字段为 ts / run_id / phase / step / event / data。

对外接口：
- EventLogger(path, run_id=...).event(...) / close()
- configure_logging(log_dir, run_id, ...) -> EventLogger
- redact_text(text) / redact(value)
- prune_runs(log_dir, keep=20)
"""

from __future__ import annotations

import json
import re
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO

# 按 key 名直接打码的字段（避免误记密钥）
SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "github_token",
    "openai_api_key",
    "password",
    "secret",
    "token",
}

# 按内容特征打码
_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{16,}"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"),
)


def redact_text(text: str) -> str:
    """对单个字符串脱敏。"""
    for pattern in _PATTERNS:
        text = pattern.sub("***", text)
    return text


def redact(value: Any) -> Any:
    """递归脱敏：敏感 key 一律 ***，字符串走正则。"""
    if isinstance(value, dict):
        return {
            key: "***" if str(key).lower() in SENSITIVE_KEYS else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _short(value: Any, limit: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    text = text.replace("\n", "\\n")
    return text if len(text) <= limit else text[: limit - 1] + "…"


class EventLogger:
    """写 JSONL 事件流，同时在控制台打印单行摘要。"""

    def __init__(
        self,
        log_path: str | Path,
        *,
        run_id: str = "",
        console: bool = True,
        console_stream: TextIO | None = None,
    ) -> None:
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.console = console
        self._stream = console_stream or sys.stderr
        self._lock = threading.Lock()
        self._handle = open(self.log_path, "a", encoding="utf-8")

    def event(
        self,
        event: str,
        *,
        phase: str | None = None,
        step: int | None = None,
        data: dict[str, Any] | None = None,
        level: str = "info",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "ts": _now(),
            "run_id": self.run_id,
            "phase": phase,
            "step": step,
            "event": event,
            "level": level,
            "data": redact(data or {}),
        }
        line = json.dumps(payload, ensure_ascii=False, default=str)
        # 加锁 + 每条 flush：后续 MCP/并发工具可能从其他线程写日志，
        # 且崩溃时也要保证已发生的事件先落盘。
        with self._lock:
            self._handle.write(line + "\n")
            self._handle.flush()
        if self.console:
            self._print(payload)
        return payload

    def _print(self, payload: dict[str, Any]) -> None:
        data = payload.get("data") or {}
        parts = [f"{key}={_short(value)}" for key, value in data.items()]
        head = f"[{payload['ts'][11:19]}] {payload['event']}"
        if payload.get("phase"):
            head += f" phase={payload['phase']}"
        if payload.get("step") is not None:
            head += f" step={payload['step']}"
        print(" ".join([head, *parts]), file=self._stream)

    def close(self) -> None:
        with self._lock:
            if not self._handle.closed:
                self._handle.close()

    def __enter__(self) -> "EventLogger":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def prune_runs(log_dir: str | Path, keep: int = 20) -> list[Path]:
    """只保留最近 keep 个 run 日志，返回被删除的文件。

    按 mtime 而不是 run_id 排序：run_id 含时间戳，但手动拷贝/恢复的文件
    mtime 才是真实「最近使用」信号。
    """
    if keep < 1:
        return []
    directory = Path(log_dir)
    if not directory.is_dir():
        return []
    files = sorted(directory.glob("*.jsonl"), key=lambda item: item.stat().st_mtime, reverse=True)
    removed: list[Path] = []
    for stale in files[keep:]:
        try:
            stale.unlink()
            removed.append(stale)
        except OSError:
            continue
    return removed


def configure_logging(
    log_dir: str | Path,
    run_id: str,
    *,
    keep_runs: int = 20,
    console: bool = True,
) -> EventLogger:
    """创建本次运行的日志器，并按保留数清理旧日志。"""
    directory = Path(log_dir)
    directory.mkdir(parents=True, exist_ok=True)
    prune_runs(directory, keep_runs)
    return EventLogger(directory / f"{run_id}.jsonl", run_id=run_id, console=console)


__all__ = [
    "EventLogger",
    "configure_logging",
    "prune_runs",
    "redact",
    "redact_text",
]