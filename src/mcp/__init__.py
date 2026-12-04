"""MCP 前置层：把 mcp.json 中的 stdio 服务器工具接入统一工具系统。

对外接口：
- McpManager / McpTool / McpError
"""

from src.mcp.manager import MAX_MCP_RESULT, McpError, McpManager, McpTool, USER_CONFIG_PATH

__all__ = ["MAX_MCP_RESULT", "McpError", "McpManager", "McpTool", "USER_CONFIG_PATH"]
