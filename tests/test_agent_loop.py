from asyncio import run

import pytest

from src.agent.agent_loop import AgentLoop, LoopError
from src.agent.deps import ChatResponse, TokenUsage, ToolCall
from src.agent.executor import ToolExecutor
from src.confirm import Confirmer
from src.log import EventLogger
from src.tool import build_builtin_registry
from src.tool.paths import PathGuard


def _response(content=None, tool_calls=None, prompt=7, completion=3):
    return ChatResponse(
        content=content,
        tool_calls=tool_calls or [],
        finish_reason="tool_calls" if tool_calls else "stop",
        usage=TokenUsage(prompt=prompt, completion=completion),
    )


def _tool_call(name, arguments, call_id="call_1"):
    return ToolCall(id=call_id, name=name, arguments=arguments)


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    async def chat(self, messages, **kwargs):
        self.requests.append({"messages": messages, **kwargs})
        if not self.responses:
            raise AssertionError("没有更多预设响应")
        return self.responses.pop(0)


@pytest.fixture()
def log(tmp_path):
    logger = EventLogger(tmp_path / "run.jsonl", run_id="test", console=False)
    yield logger
    logger.close()


def test_loop_executes_tool_then_finishes(tmp_path, log):
    registry = build_builtin_registry(PathGuard(tmp_path), confirmer=Confirmer(no_input=True))
    executor = ToolExecutor(registry)
    client = FakeClient(
        [
            _response(tool_calls=[_tool_call("write_file", '{"path": "a.txt", "content": "hi"}')]),
            _response(content="done"),
        ]
    )
    loop = AgentLoop(client, executor, log, model="fake", max_steps=5)
    messages, tokens = run(loop.run([{"role": "user", "content": "写个文件"}], phase="IMPLEMENT"))

    assert tokens == 20
    assert (tmp_path / "a.txt").read_text() == "hi"
    assert messages[-1] == {"role": "assistant", "content": "done"}
    assert any(message.get("role") == "tool" for message in messages)
    assert client.requests[0]["tools"]
    assert client.requests[1]["tools"]


def test_loop_stops_at_max_steps(tmp_path, log):
    registry = build_builtin_registry(PathGuard(tmp_path), confirmer=Confirmer(no_input=True))
    executor = ToolExecutor(registry)
    call = _tool_call("list_dir", "{}")
    client = FakeClient([_response(tool_calls=[call]) for _ in range(3)])
    loop = AgentLoop(client, executor, log, model="fake", max_steps=2)
    with pytest.raises(LoopError, match="最大步数"):
        run(loop.run([{"role": "user", "content": "x"}], phase="TEST"))


def test_loop_stops_when_token_budget_exceeded(tmp_path, log):
    registry = build_builtin_registry(PathGuard(tmp_path), confirmer=Confirmer(no_input=True))
    executor = ToolExecutor(registry)
    call = _tool_call("list_dir", "{}")
    client = FakeClient([_response(tool_calls=[call]), _response(content="done")])
    loop = AgentLoop(client, executor, log, model="fake", max_steps=5, token_budget=5)
    with pytest.raises(LoopError, match="token 超预算"):
        run(loop.run([{"role": "user", "content": "x"}], phase="TEST"))


def test_loop_invalid_tool_json_is_reported_to_model(tmp_path, log):
    registry = build_builtin_registry(PathGuard(tmp_path), confirmer=Confirmer(no_input=True))
    executor = ToolExecutor(registry)
    client = FakeClient(
        [
            _response(tool_calls=[_tool_call("read_file", "{oops")]),
            _response(content="fixed"),
        ]
    )
    loop = AgentLoop(client, executor, log, model="fake", max_steps=5)
    messages, _ = run(loop.run([{"role": "user", "content": "x"}], phase="IMPLEMENT"))
    tool_message = next(message for message in messages if message.get("role") == "tool")
    assert "JSON" in tool_message["content"]