"""前置层装配：一次性加载技能与 MCP 工具，产出可直接注册的工具列表。

功能简介：
- skills 扫描 SKILL.md，按需生成 load_skill；
- MCP 读取 mcp.json，把远端工具包装成 mcp__<server>__<tool>；
- 两者都返回 BaseTool，和内置工具走同一个 ToolRegistry / ToolExecutor；
- prompt 是技能目录片段，注入 system prompt 时使用；无技能时为空字符串；
- 单服务器/单个坏技能只记录 warnings，不让整个启动失败。

对外接口：
- Primitives(tools, prompt, warnings, skills, mcp)
- Primitives.close() -> None（async）
- load(settings) -> Primitives（async）
"""

from __future__ import annotations

from dataclasses import dataclass

from src.config import Settings, default_skills_dirs
from src.mcp import McpManager
from src.skill import SkillManager
from src.tool.base import BaseTool


@dataclass
class Primitives:
    tools: list[BaseTool]
    prompt: str
    warnings: list[str]
    skills: SkillManager
    mcp: McpManager

    async def close(self) -> None:
        await self.mcp.close()


async def load(settings: Settings) -> Primitives:
    dirs = settings.skills_dirs or default_skills_dirs(settings.repo)
    skills = SkillManager(dirs, repo=settings.repo)
    await skills.scan()
    mcp = McpManager(settings.mcp_config, repo=settings.repo)
    mcp_tools = await mcp.load()
    return Primitives(
        tools=skills.tools() + mcp_tools,
        prompt=skills.catalog(),
        warnings=skills.warnings + mcp.warnings,
        skills=skills,
        mcp=mcp,
    )


__all__ = ["Primitives", "load"]
