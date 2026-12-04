import json

import pytest

from src.memory.session import (
    MemoryPolicy,
    SessionMemory,
    estimate_tokens,
)


def _system(text="你是 coding agent"):
    return {"role": "system", "content": text}


def _user(text):
    return {"role": "user", "content": text}


def _assistant(text="", tool_calls=None):
    message = {"role": "assistant", "content": text}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return message


def _tool(text):
    return {"role": "tool", "tool_call_id": "call_1", "content": text}


def test_roundtrip(tmp_path):
    path = tmp_path / ".agent" / "session.json"
    memory = SessionMemory(path, run_id="run-1")
    memory.add(_system())
    memory.add(_user("写个 hello"))
    memory.save()

    loaded = SessionMemory.load_or_new(path)
    assert loaded.run_id == "run-1"
    assert [m["content"] for m in loaded.messages] == ["你是 coding agent", "写个 hello"]
    assert not path.with_name(path.name + ".tmp").exists()


def test_load_or_new_handles_missing_and_broken(tmp_path):
    path = tmp_path / "session.json"
    assert len(SessionMemory.load_or_new(path)) == 0

    path.write_text("{ 不是 json", encoding="utf-8")
    assert len(SessionMemory.load_or_new(path)) == 0

    path.write_text(json.dumps({"messages": "bad"}), encoding="utf-8")
    assert len(SessionMemory.load_or_new(path)) == 0


def test_replace_commits_loop_result(tmp_path):
    memory = SessionMemory(tmp_path / "session.json", run_id="r")
    memory.add(_system())
    loop_messages = memory.messages
    loop_messages.append(_user("第二轮"))
    memory.replace(loop_messages)

    assert len(memory) == 2
    assert memory.messages[-1]["content"] == "第二轮"


def test_add_rejects_non_message(tmp_path):
    memory = SessionMemory(tmp_path / "session.json")
    with pytest.raises(ValueError):
        memory.add({"content": "没有 role"})


def test_estimate_tokens_grows_with_content():
    small = estimate_tokens([_user("你好")])
    big = estimate_tokens([_user("你好" * 500)])
    assert small < big
    assert estimate_tokens([]) == 0


def test_window_keeps_system_and_tail(tmp_path):
    policy = MemoryPolicy(max_chars=2_000, max_messages=5, min_tail_messages=3)
    memory = SessionMemory(tmp_path / "session.json", policy=policy)
    memory.add(_system())
    for index in range(10):
        memory.add(_user(f"第 {index} 条消息"))

    window = memory.for_model()
    assert window[0]["role"] == "system"
    assert len(window) <= policy.max_messages
    assert window[-1]["content"] == "第 9 条消息"


def test_window_never_starts_with_tool(tmp_path):
    """assistant 调用被截掉时，tool 结果不能单独留在窗口开头。"""
    policy = MemoryPolicy(max_chars=2_000, max_messages=4, min_tail_messages=1)
    memory = SessionMemory(tmp_path / "session.json", policy=policy)
    memory.add(_system())
    memory.add(_user("改代码"))
    memory.add(
        _assistant(
            "",
            [{"id": "call_1", "type": "function", "function": {"name": "read_file", "arguments": "{}"}}],
        )
    )
    memory.add(_tool("文件内容"))
    memory.add(_assistant("已完成"))

    window = memory.for_model()
    assert window[0]["role"] == "system"
    assert window[1]["role"] != "tool"
    assert any(m["role"] == "tool" for m in window)


def test_summary_counts_dropped(tmp_path):
    policy = MemoryPolicy(max_chars=2_000, max_messages=3, min_tail_messages=1)
    memory = SessionMemory(tmp_path / "session.json", policy=policy)
    memory.add(_system())
    for index in range(10):
        memory.add(_user(f"消息 {index}"))

    summary = memory.summary()
    assert summary["messages"] == 11
    assert summary["window_messages"] <= 3
    assert summary["dropped"] == 11 - summary["window_messages"]


def test_policy_validation():
    with pytest.raises(ValueError):
        MemoryPolicy(max_chars=100)
    with pytest.raises(ValueError):
        MemoryPolicy(max_messages=5, min_tail_messages=6)