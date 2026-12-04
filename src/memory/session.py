"""会话记忆（L1 工作记忆）：保存当前 run 的对话，支持续跑与发送前截断。

功能简介
--------
- 持有 messages（含 assistant 的 tool_calls 与 role=tool 结果），是本次 run 唯一的对话来源；
- 发给模型前按预算生成窗口副本：保留开头的 system、优先保留最近消息，
  且窗口绝不从 role=tool 开始，避免把「assistant 调用工具」和「工具结果」切成两半；
- 快照落盘到 <repo>/.agent/session.json，`--resume` 时恢复。

分层说明（spec/01-product.md §4 D-18）
- L1 工作记忆：本模块（messages）；
- L2 运行状态：src/memory/state.py（阶段、测试结果、token 用量）；
- 不记录长期用户偏好；审计轨迹由 src/log.py 的 JSONL 负责。

对外接口
--------
- MemoryPolicy：截断预算（max_chars / max_messages / min_tail_messages）；
- estimate_tokens(messages) -> int：粗略 token 估算，只用于预算，真实用量以 API 为准；
- SessionMemory.load_or_new(path, run_id=..., policy=...)：加载快照或新建；
- memory.add(message) / memory.add_many(messages)：追加消息（原样保存）；
- memory.for_model() -> list[dict]：截断后的副本，循环发给模型时用它；
- memory.replace(messages)：用循环返回的新列表整体替换历史（提交点）；
- memory.save() -> Path：原子落盘；
- memory.summary() -> dict：消息数与估算 token，供日志记录。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# 快照格式版本：字段变动时递增，load_or_new 可据此做兼容。
SESSION_VERSION = 1


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _message_chars(message: dict[str, Any]) -> int:
    """单条消息的字符量：content + 工具调用名/参数。"""
    size = 0
    content = message.get("content")
    if isinstance(content, str):
        size += len(content)
    elif content:
        size += len(json.dumps(content, ensure_ascii=False))
    for call in message.get("tool_calls") or []:
        function = call.get("function") or {}
        size += len(function.get("name") or "") + len(function.get("arguments") or "")
    return size


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """粗略估算 token：中文约 1~2 字符/token，英文约 4 字符/token，取 //2 折中。

    只用于「该不该截断」的判断；精确值来自响应里的 usage。
    """
    chars = sum(_message_chars(message) for message in messages)
    return chars // 2 + len(messages) * 4


@dataclass(frozen=True)
class MemoryPolicy:
    """发送窗口预算。min_tail_messages 保证窗口至少留下最近几条，避免只剩 system。"""

    max_chars: int = 80_000
    max_messages: int = 200
    min_tail_messages: int = 8

    def __post_init__(self) -> None:
        if self.max_chars < 2_000:
            raise ValueError("max_chars 至少 2000")
        if self.max_messages < 2:
            raise ValueError("max_messages 至少 2")
        if not 1 <= self.min_tail_messages <= self.max_messages:
            raise ValueError("min_tail_messages 必须在 1..max_messages 之间")


class SessionMemory:
    """一次 run 的对话历史；每次发给模型的是截断后的窗口副本，历史本身不丢。"""

    def __init__(
        self,
        path: str | Path,
        *,
        run_id: str = "",
        policy: MemoryPolicy | None = None,
        messages: list[dict[str, Any]] | None = None,
    ) -> None:
        self.path = Path(path)
        self.run_id = run_id
        self.policy = policy or MemoryPolicy()
        self._messages: list[dict[str, Any]] = [dict(message) for message in (messages or [])]

    # ---- 构造与持久化 -------------------------------------------------

    @classmethod
    def load_or_new(
        cls,
        path: str | Path,
        *,
        run_id: str | None = None,
        policy: MemoryPolicy | None = None,
    ) -> "SessionMemory":
        """有合法快照就恢复；文件缺失/损坏时返回空会话，不让 --resume 直接崩。"""
        path = Path(path)
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                messages = data.get("messages")
                if isinstance(messages, list):
                    return cls(
                        path,
                        run_id=data.get("run_id") or run_id or "",
                        policy=policy,
                        messages=messages,
                    )
            except (OSError, ValueError, TypeError):
                pass
        return cls(path, run_id=run_id or "", policy=policy)

    def save(self) -> Path:
        """原子落盘：先写 .tmp 再 os.replace，避免中断留下半个 JSON。"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": SESSION_VERSION,
            "run_id": self.run_id,
            "saved_at": _now(),
            "messages": self._messages,
        }
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)
        return self.path

    # ---- 增删改查 -----------------------------------------------------

    def add(self, message: dict[str, Any]) -> None:
        if not isinstance(message, dict) or not message.get("role"):
            raise ValueError("消息必须是带 role 的 dict")
        self._messages.append(dict(message))

    def add_many(self, messages: list[dict[str, Any]]) -> None:
        for message in messages:
            self.add(message)

    def replace(self, messages: list[dict[str, Any]]) -> None:
        """循环结束把新列表提交回来；历史以这次提交为准。"""
        if not isinstance(messages, list):
            raise TypeError("replace 需要 list")
        self._messages = [dict(message) for message in messages]

    def clear(self) -> None:
        self._messages.clear()

    @property
    def messages(self) -> list[dict[str, Any]]:
        return [dict(message) for message in self._messages]

    def __len__(self) -> int:
        return len(self._messages)

    # ---- 发给模型的窗口 -------------------------------------------------

    def for_model(self) -> list[dict[str, Any]]:
        return [dict(message) for message in self._window()]

    def _fits(self, messages: list[dict[str, Any]]) -> bool:
        if len(messages) > self.policy.max_messages:
            return False
        return sum(_message_chars(message) for message in messages) <= self.policy.max_chars

    def _window(self) -> list[dict[str, Any]]:
        messages = self._messages
        if self._fits(messages):
            return messages

        # 开头的 system 必须保留（阶段提示词/规则都在里面）。
        head: list[dict[str, Any]] = []
        index = 0
        while index < len(messages) and messages[index].get("role") == "system":
            head.append(messages[index])
            index += 1
        body = messages[index:]

        # 从尾部往前装：先保证 min_tail_messages，再受预算约束。
        selected: list[dict[str, Any]] = []
        chars = 0
        for message in reversed(body):
            selected.append(message)
            chars += _message_chars(message)
            if len(selected) >= self.policy.max_messages - len(head):
                break
            if len(selected) >= self.policy.min_tail_messages and chars >= self.policy.max_chars:
                break
        selected.reverse()

        # 窗口不能以 tool 开头：它的 assistant 调用已被截掉，单独留下会被 API 拒绝。
        while selected and selected[0].get("role") == "tool":
            selected.pop(0)
        return head + selected

    def summary(self) -> dict[str, int]:
        window = self._window()
        return {
            "messages": len(self._messages),
            "window_messages": len(window),
            "est_tokens": estimate_tokens(window),
            "dropped": len(self._messages) - len(window),
        }