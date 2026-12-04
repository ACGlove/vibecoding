from asyncio import run

from src.config import Settings
from src.primitives import load


def test_load_aggregates_skill_tool_and_prompt(tmp_path):
    skills_dir = tmp_path / "skills"
    skill_dir = skills_dir / "demo"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: demo\ndescription: 演示技能\n---\n\n正文内容\n",
        encoding="utf-8",
    )
    mcp_config = tmp_path / "mcp.json"
    mcp_config.write_text('{"mcpServers": {}}', encoding="utf-8")

    primitives = run(
        load(
            Settings(
                repo=tmp_path,
                skills_dirs=[str(skills_dir)],
                mcp_config=str(mcp_config),
            )
        )
    )
    try:
        assert [tool.name for tool in primitives.tools] == ["load_skill"]
        assert "demo: 演示技能" in primitives.prompt
        assert primitives.warnings == []
        assert run(primitives.tools[0].execute(name="demo")) == "正文内容"
    finally:
        run(primitives.close())
