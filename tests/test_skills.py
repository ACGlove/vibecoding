from asyncio import run
from pathlib import Path

import pytest

from src.skill import SkillManager


def _write_skill(root: Path, dirname: str, name: str, description: str, body: str) -> Path:
    directory = root / dirname
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n",
        encoding="utf-8",
    )
    return directory


def test_scan_generates_load_skill_and_catalog(tmp_path):
    skills_dir = tmp_path / "skills"
    _write_skill(skills_dir, "git-commit", "git-commit", "生成提交信息", "先看 git diff，再写一行摘要。")

    manager = SkillManager([skills_dir])
    tools = run(manager.load())

    assert [tool.name for tool in tools] == ["load_skill"]
    assert run(tools[0].execute(name="git-commit")) == "先看 git diff，再写一行摘要。"
    assert "git-commit: 生成提交信息" in manager.catalog()


def test_later_directory_overrides_same_skill(tmp_path):
    builtin = tmp_path / "builtin"
    repo = tmp_path / "repo"
    _write_skill(builtin, "demo", "demo", "内置版本", "old")
    _write_skill(repo, "demo", "demo", "仓库版本", "new")

    manager = SkillManager([builtin, repo])
    skills = run(manager.scan())

    assert len(skills) == 1
    assert skills[0].description == "仓库版本"
    assert run(manager.load_skill("demo")) == "new"


def test_bad_skill_is_skipped_with_warning(tmp_path):
    skills_dir = tmp_path / "skills"
    _write_skill(skills_dir, "good", "good", "可用", "body")
    bad = skills_dir / "bad"
    bad.mkdir()
    (bad / "SKILL.md").write_text("没有 frontmatter", encoding="utf-8")

    manager = SkillManager([skills_dir])
    skills = run(manager.scan())

    assert [skill.name for skill in skills] == ["good"]
    assert any("解析失败" in warning for warning in manager.warnings)


def test_repo_placeholder_in_skill_dir(tmp_path):
    repo = tmp_path / "repo"
    _write_skill(repo / ".agent" / "skills", "demo", "demo", "仓库技能", "body")

    manager = SkillManager(["<repo>/.agent/skills"], repo=repo)
    skills = run(manager.scan())

    assert [skill.name for skill in skills] == ["demo"]


def test_no_skills_has_zero_tool_and_empty_catalog(tmp_path):
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()

    manager = SkillManager([skills_dir])

    assert run(manager.load()) == []
    assert manager.catalog() == ""


def test_load_unknown_skill_raises(tmp_path):
    manager = SkillManager([tmp_path])

    with pytest.raises(ValueError, match="未知技能"):
        run(manager.load_skill("missing"))


def test_catalog_respects_limit(tmp_path):
    skills_dir = tmp_path / "skills"
    for index in range(5):
        _write_skill(
            skills_dir,
            f"skill-{index}",
            f"skill-{index}",
            "很长的描述" * 10,
            "body",
        )

    manager = SkillManager([skills_dir])
    run(manager.scan())
    catalog = manager.catalog(limit=60)

    assert len(catalog) <= 60
    assert "技能目录已截断" in catalog
