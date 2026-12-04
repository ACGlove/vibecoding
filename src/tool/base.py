"""统一工具格式：所有工具（内置、技能、MCP）都继承或实例化为 BaseTool。

功能简介：
- BaseTool 固定 name / description / parameters 三个 schema 字段；
- 普通工具传一个协程 handler，BaseTool.execute() 负责 await；
- 特殊工具（如 MCP）可继承并覆盖 execute()，注册表与执行器无需分支；
- definition() 生成 OpenAI function calling 所需的 tools 定义。

对外接口：
- BaseTool(name, description, parameters, handler=None)
- BaseTool.execute(**arguments) -> str（async）
- BaseTool.definition() -> dict[str, Any]
- ToolHandler
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable

ToolHandler = Callable[..., Awaitable[str]]


class BaseTool:
    def __init__(
        self,
        name: str,
        description: str,
        parameters: dict[str, Any],
        handler: ToolHandler | None = None,
    ) -> None:
        self.name = name
        self.description = description
        self.parameters = parameters
        self.handler = handler

    async def execute(self, **arguments: Any) -> str:
        """执行工具；handler 为 None 时由子类覆盖。"""
        if self.handler is None:
            raise NotImplementedError(f"工具 {self.name} 未实现 execute()")
        return await self.handler(**arguments)

    def definition(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


__all__ = ["BaseTool", "ToolHandler"]
