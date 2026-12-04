"""MCP 前置层：读取 mcp.json，连接 stdio MCP 服务器，把工具包装成 BaseTool。

功能简介：
- 配置位置：<repo>/mcp.json，或 ~/.config/agent-vibecoding/mcp.json；
- 每个 mcpServers 条目通过官方 mcp SDK 的 stdio_client + ClientSession 连接；
- 工具命名为 mcp__<server>__<tool>，与内置工具、技能工具统一成 BaseTool；
- 单服务器连接/列工具失败只记 warning 并跳过，不影响其他服务器；
- 结果拼接 content 文本，截断 8000 字符；isError=true 转为工具错误；
- close() 关闭所有 session 与子进程。

对外接口：
- McpError
- McpTool
- McpManager(config_path=None, repo=None, timeout=30.0)
- McpManager.load() -> list[BaseTool]（async）
- McpManager.tools() -> list[BaseTool]
- McpManager.call_tool(server, name, arguments) -> str（async）
- McpManager.close() -> None（async）
"""

from __future__ import annotations

import asyncio
import json
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from src.tool.base import BaseTool

MAX_MCP_RESULT = 8000
USER_CONFIG_PATH = Path.home() / ".config" / "agent-vibecoding" / "mcp.json"


class McpError(RuntimeError):
    """MCP 工具调用失败；由 ToolExecutor 转成文本 observation。"""


def _get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _content_text(result: Any) -> str:
    """只取可读文本；图片等二进制内容不塞进上下文。"""
    parts: list[str] = []
    for item in _get(result, "content", None) or []:
        text = _get(item, "text", None)
        if isinstance(text, str):
            parts.append(text)
            continue
        kind = _get(item, "type", "") or type(item).__name__
        parts.append(f"[{kind}]")
    if parts:
        return "\n".join(parts)
    structured = _get(result, "structured_content", None)
    if structured is not None:
        return json.dumps(structured, ensure_ascii=False)
    return ""


class McpTool(BaseTool):
    """把远端 MCP 工具适配成 BaseTool；execute 委托给 McpManager。"""

    def __init__(
        self,
        manager: "McpManager",
        server: str,
        remote_name: str,
        description: str,
        parameters: dict[str, Any],
    ) -> None:
        super().__init__(
            name=f"mcp__{server}__{remote_name}",
            description=description,
            parameters=parameters,
            handler=None,
        )
        self.manager = manager
        self.server = server
        self.remote_name = remote_name

    async def execute(self, **arguments: Any) -> str:
        return await self.manager.call_tool(self.server, self.remote_name, arguments)


class McpManager:
    def __init__(
        self,
        config_path: str | Path | None = None,
        repo: str | Path | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.repo = Path(repo).resolve() if repo is not None else None
        self.config_path = Path(config_path).expanduser() if config_path else None
        if self.config_path is not None and not self.config_path.is_absolute() and self.repo is not None:
            self.config_path = self.repo / self.config_path
        self.timeout = timeout
        self.warnings: list[str] = []
        self._tools: list[BaseTool] = []
        self._sessions: dict[str, ClientSession] = {}
        self._stacks: dict[str, AsyncExitStack] = {}
        self._loaded = False

    async def load(self) -> list[BaseTool]:
        if self._loaded:
            return list(self._tools)
        self._loaded = True
        path, servers, error = await asyncio.to_thread(self._read_config)
        if error:
            self.warnings.append(error)
            return []
        if path is None:
            return []
        for server_name, config in servers.items():
            if not isinstance(config, dict) or not config.get("command"):
                self.warnings.append(f"MCP 服务器 {server_name} 缺少 command，已跳过")
                continue
            await self._connect(server_name, config)
        return list(self._tools)

    def tools(self) -> list[BaseTool]:
        return list(self._tools)

    async def call_tool(self, server: str, name: str, arguments: dict[str, Any]) -> str:
        session = self._sessions.get(server)
        if session is None:
            raise McpError(f"MCP 服务器 {server} 未连接")
        try:
            result = await asyncio.wait_for(
                session.call_tool(name, arguments), timeout=self.timeout
            )
        except asyncio.TimeoutError as exc:
            raise McpError(f"MCP 工具 {server}/{name} 调用超时（{self.timeout}s）") from exc
        is_error = _get(result, "is_error", _get(result, "isError", False))
        text = _content_text(result)
        if is_error:
            raise McpError(text or f"MCP 工具 {server}/{name} 返回错误")
        if len(text) > MAX_MCP_RESULT:
            text = text[:MAX_MCP_RESULT] + f"\n...（MCP 输出过长，已截断，共 {len(text)} 字符）"
        return text

    async def close(self) -> None:
        for server, stack in list(self._stacks.items()):
            try:
                await stack.aclose()
            except Exception as exc:  # 关闭失败只告警，不影响进程继续退出
                self.warnings.append(f"MCP 服务器 {server} 关闭失败：{exc}")
        self._stacks.clear()
        self._sessions.clear()
        self._tools.clear()
        self._loaded = False

    async def _connect(self, server_name: str, config: dict[str, Any]) -> None:
        stack = AsyncExitStack()
        try:
            params = StdioServerParameters(
                command=config["command"],
                args=list(config.get("args") or []),
                env=config.get("env"),
                cwd=config.get("cwd"),
            )
            read, write = await asyncio.wait_for(
                stack.enter_async_context(stdio_client(params)), timeout=self.timeout
            )
            session = await asyncio.wait_for(
                stack.enter_async_context(ClientSession(read, write)), timeout=self.timeout
            )
            await asyncio.wait_for(session.initialize(), timeout=self.timeout)
            listed = await asyncio.wait_for(session.list_tools(), timeout=self.timeout)
        except Exception as exc:
            await stack.aclose()
            self.warnings.append(f"MCP 服务器 {server_name} 连接失败：{exc}")
            return

        self._stacks[server_name] = stack
        self._sessions[server_name] = session
        for tool in _get(listed, "tools", None) or []:
            remote_name = _get(tool, "name", "")
            if not remote_name:
                continue
            schema = _get(tool, "input_schema", None) or _get(tool, "inputSchema", None) or {}
            if not isinstance(schema, dict):
                schema = {}
            schema = dict(schema)
            schema.setdefault("type", "object")
            schema.setdefault("properties", {})
            self._tools.append(
                McpTool(
                    manager=self,
                    server=server_name,
                    remote_name=remote_name,
                    description=_get(tool, "description", "") or f"MCP 工具 {server_name}/{remote_name}",
                    parameters=schema,
                )
            )

    def _read_config(self) -> tuple[Path | None, dict[str, Any], str | None]:
        candidates = [self.config_path] if self.config_path else []
        if not self.config_path:
            if self.repo is not None:
                candidates.append(self.repo / "mcp.json")
            candidates.append(USER_CONFIG_PATH)
        for path in candidates:
            if path is None or not path.is_file():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                return None, {}, f"MCP 配置 {path} 读取失败：{exc}"
            servers = data.get("mcpServers", {}) if isinstance(data, dict) else {}
            if not isinstance(servers, dict):
                return None, {}, f"MCP 配置 {path} 的 mcpServers 必须是对象"
            return path, servers, None
        if self.config_path is not None:
            return None, {}, f"MCP 配置 {self.config_path} 不存在"
        return None, {}, None


__all__ = ["MAX_MCP_RESULT", "McpError", "McpManager", "McpTool", "USER_CONFIG_PATH"]
