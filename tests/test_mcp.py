import json
from asyncio import run
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

import src.mcp.manager as manager_module
from src.mcp import McpError, McpManager


class FakeSession:
    instances: list["FakeSession"] = []

    def __init__(self, read, write):
        self.server = read
        self.calls: list[tuple[str, dict]] = []
        self.closed = False
        FakeSession.instances.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self.closed = True

    async def initialize(self):
        return None

    async def list_tools(self):
        return SimpleNamespace(
            tools=[
                SimpleNamespace(
                    name="echo",
                    description="回显文本",
                    input_schema={
                        "type": "object",
                        "properties": {"text": {"type": "string"}},
                        "required": ["text"],
                    },
                )
            ]
        )

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        text = arguments.get("text", "")
        if text == "error":
            return _result("远端报错", is_error=True)
        if text == "long":
            return _result("x" * 9000)
        return _result("ok")


def _result(text: str, is_error: bool = False):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        is_error=is_error,
    )


@asynccontextmanager
async def _fake_stdio(params):
    if params.command == "bad":
        raise RuntimeError("boom")
    yield (params.command, "write")


@pytest.fixture(autouse=True)
def _reset_sessions():
    FakeSession.instances = []


def _config(tmp_path, servers):
    path = tmp_path / "mcp.json"
    path.write_text('{"mcpServers": ' + json.dumps(servers) + "}", encoding="utf-8")
    return path


def test_load_wraps_tools_and_calls_them(tmp_path, monkeypatch):
    monkeypatch.setattr(manager_module, "stdio_client", _fake_stdio)
    monkeypatch.setattr(manager_module, "ClientSession", FakeSession)

    manager = McpManager(_config(tmp_path, {"srv": {"command": "srv"}}))
    tools = run(manager.load())

    assert [tool.name for tool in tools] == ["mcp__srv__echo"]
    assert tools[0].parameters["properties"]["text"]["type"] == "string"
    assert run(tools[0].execute(text="hi")) == "ok"
    assert FakeSession.instances[0].calls == [("echo", {"text": "hi"})]

    run(manager.close())
    assert FakeSession.instances[0].closed is True


def test_bad_server_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(manager_module, "stdio_client", _fake_stdio)
    monkeypatch.setattr(manager_module, "ClientSession", FakeSession)

    manager = McpManager(
        _config(
            tmp_path,
            {
                "bad": {"command": "bad"},
                "good": {"command": "good"},
            },
        )
    )
    tools = run(manager.load())

    assert [tool.name for tool in tools] == ["mcp__good__echo"]
    assert any("bad" in warning for warning in manager.warnings)
    run(manager.close())


def test_tool_error_becomes_mcp_error(tmp_path, monkeypatch):
    monkeypatch.setattr(manager_module, "stdio_client", _fake_stdio)
    monkeypatch.setattr(manager_module, "ClientSession", FakeSession)

    manager = McpManager(_config(tmp_path, {"srv": {"command": "srv"}}))
    run(manager.load())

    with pytest.raises(McpError, match="远端报错"):
        run(manager.call_tool("srv", "echo", {"text": "error"}))
    run(manager.close())


def test_long_result_is_truncated(tmp_path, monkeypatch):
    monkeypatch.setattr(manager_module, "stdio_client", _fake_stdio)
    monkeypatch.setattr(manager_module, "ClientSession", FakeSession)

    manager = McpManager(_config(tmp_path, {"srv": {"command": "srv"}}))
    run(manager.load())

    text = run(manager.call_tool("srv", "echo", {"text": "long"}))
    assert "已截断" in text
    assert len(text) < 9000
    run(manager.close())


def test_missing_explicit_config_warns(tmp_path):
    manager = McpManager(tmp_path / "missing.json")

    assert run(manager.load()) == []
    assert any("不存在" in warning for warning in manager.warnings)
