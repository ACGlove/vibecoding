"""技能管理器：扫描 SKILL.md、维护技能目录、按需加载正文。

功能简介：
- 技能目录：skills/<name>/SKILL.md；frontmatter 只解析 name / description，
  正文不进入常驻 prompt，只有 load_skill(name) 时才返回；
- 扫描顺序即优先级：后面的目录覆盖前面的同名技能；
- 无技能时不注册 load_skill，也不产生 prompt 开销；
- 解析失败只记录 warning，不阻断启动。

对外接口：
- Skill(name, description, body, path)
- SkillManager(dirs=None, repo=None)
- SkillManager.scan() -> list[Skill]（async）
- SkillManager.load() -> list[BaseTool]（async）
- SkillManager.tools() -> list[BaseTool]
- SkillManager.catalog(limit=2000) -> str
- SkillManager.load_skill(name) -> str（async）
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from src.tool.base import BaseTool

DEFAULT_CATALOG_LIMIT = 2000


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    body: str
    path: Path


class SkillManager:
    def __init__(
        self,
        dirs: Iterable[str | Path] | None = None,
        repo: str | Path | None = None,
    ) -> None:
        self.repo = Path(repo).resolve() if repo is not None else None
        self.dirs = [Path(item).expanduser() for item in (dirs or [])]
        self.skills: dict[str, Skill] = {}
        self.warnings: list[str] = []
        self._scanned = False

    async def scan(self) -> list[Skill]:
        """扫描所有技能目录；同一 SkillManager 重复调用只扫描一次。"""
        if not self._scanned:
            skills, warnings = await asyncio.to_thread(self._scan_sync)
            self.skills = skills
            self.warnings = warnings
            self._scanned = True
        return sorted(self.skills.values(), key=lambda skill: skill.name)

    def tools(self) -> list[BaseTool]:
        """存在技能时才返回 load_skill，避免无技能时多一个工具定义。"""
        if not self.skills:
            return []
        return [
            BaseTool(
                name="load_skill",
                description="按名称加载技能正文；先根据技能目录选择需要的技能。",
                parameters={
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "技能名称，来自技能目录"},
                    },
                    "required": ["name"],
                    "additionalProperties": False,
                },
                handler=self._load_skill_tool,
            )
        ]

    async def load(self) -> list[BaseTool]:
        await self.scan()
        return self.tools()

    async def load_skill(self, name: str) -> str:
        await self.scan()
        skill = self.skills.get(name)
        if skill is None:
            available = ", ".join(sorted(self.skills)) or "无"
            raise ValueError(f"未知技能：{name}；可用技能：{available}")
        return skill.body

    def catalog(self, limit: int = DEFAULT_CATALOG_LIMIT) -> str:
        """生成常驻 prompt 的轻量目录：每行 name: description。"""
        lines = [
            f"- {skill.name}: {skill.description}"
            for skill in sorted(self.skills.values(), key=lambda item: item.name)
        ]
        text = "\n".join(lines)
        if len(text) <= limit:
            return text
        suffix = f"\n...（技能目录已截断，共 {len(self.skills)} 个技能）"
        if limit <= len(suffix):
            return suffix[:limit]
        # 保留完整行，避免把最后一条截成半个名字。
        cut = text[: limit - len(suffix)].rsplit("\n", 1)[0]
        return f"{cut}{suffix}"

    async def _load_skill_tool(self, name: str) -> str:
        return await self.load_skill(name)

    def _scan_sync(self) -> tuple[dict[str, Skill], list[str]]:
        skills: dict[str, Skill] = {}
        warnings: list[str] = []
        for directory in self.dirs:
            base = self._resolve_dir(directory)
            if not base.is_dir():
                continue
            try:
                children = sorted(base.iterdir(), key=lambda item: item.name)
            except OSError as exc:
                warnings.append(f"技能目录 {base} 无法读取：{exc}")
                continue
            for child in children:
                if not child.is_dir():
                    continue
                path = child / "SKILL.md"
                if not path.is_file():
                    continue
                try:
                    skill = _parse_skill(path)
                except (OSError, ValueError) as exc:
                    warnings.append(f"技能 {path} 解析失败：{exc}")
                    continue
                # 后扫描的目录覆盖前面的同名技能，实现仓库 > 用户 > 内置。
                skills[skill.name] = skill
        return skills, warnings

    def _resolve_dir(self, directory: Path) -> Path:
        raw = str(directory)
        if "<repo>" in raw:
            if self.repo is None:
                return directory
            return Path(raw.replace("<repo>", str(self.repo))).resolve()
        if directory.is_absolute():
            return directory
        if self.repo is not None:
            return (self.repo / directory).resolve()
        return directory.resolve()


def _parse_skill(path: Path) -> Skill:
    text = path.read_text(encoding="utf-8").lstrip("\ufeff")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("缺少 frontmatter 起始 ---")
    end = next((index for index in range(1, len(lines)) if lines[index].strip() == "---"), None)
    if end is None:
        raise ValueError("frontmatter 未闭合")
    meta: dict[str, str] = {}
    for line in lines[1:end]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, value = stripped.partition(":")
        if not separator:
            raise ValueError(f"无法解析 frontmatter 行：{line}")
        meta[key.strip()] = value.strip().strip("\"'")
    name = meta.get("name", "").strip()
    description = meta.get("description", "").strip()
    if not name:
        raise ValueError("缺少 name")
    if not description:
        raise ValueError("缺少 description")
    body = "\n".join(lines[end + 1 :]).strip()
    return Skill(name=name, description=description, body=body, path=path)


__all__ = ["DEFAULT_CATALOG_LIMIT", "Skill", "SkillManager"]
