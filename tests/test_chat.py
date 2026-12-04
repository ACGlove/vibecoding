from asyncio import run
from types import SimpleNamespace

from src.agent.deps import ChatClient, TokenUsage, ToolCall
from src.config import DEFAULT_MODEL, Settings


def _tool_delta(index=0, call_id=None, name=None, arguments=None):
    return SimpleNamespace(
        index=index,
        id=call_id,
        function=SimpleNamespace(name=name, arguments=arguments),
    )


def _chunk(content=None, tool_calls=None, finish_reason=None, usage=None):
    delta = SimpleNamespace(content=content, tool_calls=tool_calls or [])
    choice = SimpleNamespace(delta=delta, finish_reason=finish_reason)
    return SimpleNamespace(choices=[choice], usage=usage)


class FakeCompletions:
    def __init__(self, response):
        self.response = response
        self.request = None

    async def create(self, **kwargs):
        self.request = kwargs
        return self.response


class FakeOpenAI:
    def __init__(self, response):
        self.chat = SimpleNamespace(completions=FakeCompletions(response))


def test_chat_normalizes_response(tmp_path):
    fake = FakeOpenAI(
        SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=None,
                        tool_calls=[
                            SimpleNamespace(
                                id="call_1",
                                function=SimpleNamespace(
                                    name="read_file",
                                    arguments='{"path": "a.py"}',
                                ),
                            )
                        ],
                    ),
                    finish_reason="tool_calls",
                )
            ],
            usage=SimpleNamespace(prompt_tokens=11, completion_tokens=4),
        )
    )
    chat = ChatClient(Settings(repo=tmp_path), client=fake)
    response = run(
        chat.chat(
            [{"role": "user", "content": "hi"}],
            tools=[{"type": "function", "function": {"name": "read_file"}}],
        )
    )

    assert response.tool_calls == [ToolCall("call_1", "read_file", '{"path": "a.py"}')]
    assert response.usage == TokenUsage(prompt=11, completion=4)
    assert response.finish_reason == "tool_calls"
    assert response.assistant_message() == {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "call_1",
                "type": "function",
                "function": {"name": "read_file", "arguments": '{"path": "a.py"}'},
            }
        ],
    }
    request = fake.chat.completions.request
    assert request["model"] == DEFAULT_MODEL
    assert request["temperature"] == 0.2
    assert request["tool_choice"] == "auto"
    assert request["tools"]
    assert "stream" not in request


def test_chat_parses_stream(tmp_path):
    async def stream():
        yield _chunk(content="你")
        yield _chunk(content="好")
        yield _chunk(tool_calls=[_tool_delta(0, "call_1", "read_file", '{"path"')])
        yield _chunk(tool_calls=[_tool_delta(0, None, None, ': "a.py"}')])
        yield _chunk(finish_reason="tool_calls")
        # OpenAI 在 include_usage 时最后补一个只有 usage 的 chunk。
        yield SimpleNamespace(
            choices=[],
            usage=SimpleNamespace(prompt_tokens=8, completion_tokens=4),
        )

    fake = FakeOpenAI(stream())
    chat = ChatClient(Settings(repo=tmp_path), client=fake)
    response = run(chat.chat([{"role": "user", "content": "hi"}], stream=True))

    assert response.content == "你好"
    assert response.tool_calls == [ToolCall("call_1", "read_file", '{"path": "a.py"}')]
    assert response.usage == TokenUsage(prompt=8, completion=4)
    assert response.finish_reason == "tool_calls"
    assert fake.chat.completions.request["stream"] is True
    assert fake.chat.completions.request["stream_options"] == {"include_usage": True}