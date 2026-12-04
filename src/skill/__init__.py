"""技能前置层：扫描 skills/ 下的 SKILL.md 并暴露 load_skill 工具。

对外接口：
- SkillManager / Skill
"""

from src.skill.manager import DEFAULT_CATALOG_LIMIT, Skill, SkillManager

__all__ = ["DEFAULT_CATALOG_LIMIT", "Skill", "SkillManager"]
