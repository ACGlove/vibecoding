from asyncio import run

import pytest

from src.agent.executor import ToolExecutor
from src.confirm import Confirmer
from src.tool import BaseTool, build_builtin_registry
from src.tool.paths import PathGuard


@pytest.fixture()
def executor(tmp_path):
    guard = PathGuard(tmp_path)
    registry = build_builtin_registry(guard, confirmer=Confirmer(no_input=True))
    return ToolExecutor(registry)


def test_builtin_tools_registered(executor):
    assert executor.names() == [
        "edit_file",
        "grep",
        "list_dir",
        "read_file",
        "run_shell",
        "write_file",
    ]
    assert all(isinstance(executor.registry.get(name), BaseTool) for name in executor.names())
    definitions = executor.definitions()
    assert definitions[0]["type"] == "function"
    assert definitions[0]["function"]["name"]


def test_write_read_edit(executor, tmp_path):
    assert "已写入" in run(executor.execute("write_file", {"path": "a.py", "content": "x = 1\ny = 2\n"}))
    content = run(executor.execute("read_file", {"path": "a.py"}))
    assert "1 | x = 1" in content
    assert "2 | y = 2" in content

    assert "已修改" in run(
        executor.execute("edit_file", {"path": "a.py", "old_string": "x = 1", "new_string": "x = 42"})
    )
    assert (tmp_path / "a.py").read_text() == "x = 42\ny = 2\n"


def test_read_file_range(executor):
    run(executor.execute("write_file", {"path": "b.py", "content": "a\nb\nc\nd\n"}))
    content = run(executor.execute("read_file", {"path": "b.py", "offset": 2, "limit": 2}))
    assert "2-3/4" in content
    assert "b" in content and "c" in content


def test_edit_requires_unique_match(executor):
    run(executor.execute("write_file", {"path": "c.py", "content": "x\nx\n"}))
    result = run(executor.execute("edit_file", {"path": "c.py", "old_string": "x", "new_string": "y"}))
    assert "出现 2 次" in result
    missing = run(executor.execute("edit_file", {"path": "c.py", "old_string": "zzz", "new_string": "y"}))
    assert "未找到" in missing


def test_list_dir_and_grep(executor):
    run(executor.execute("write_file", {"path": "pkg/mod.py", "content": "def main():\n    return 1\n"}))
    listing = run(executor.execute("list_dir", {"path": "."}))
    assert "pkg/" in listing and "mod.py" in listing
    hits = run(executor.execute("grep", {"pattern": "def main", "include": "*.py"}))
    assert "pkg/mod.py:1:" in hits


def test_unknown_tool_and_bad_arguments(executor):
    assert "未知工具" in run(executor.execute("nope", {}))
    assert "JSON" in run(executor.execute("read_file", "{not json"))
    assert "参数" in run(executor.execute("read_file", {"path": 3}))


def test_run_shell_echo(executor):
    result = run(executor.execute("run_shell", {"command": "echo hello-agent"}))
    assert "exit=0" in result
    assert "hello-agent" in result


def test_run_shell_install_denied_without_approval(executor):
    result = run(executor.execute("run_shell", {"command": "pip install requests"}))
    assert "命令被拒绝" in result


def test_run_shell_install_approved(tmp_path):
    registry = build_builtin_registry(PathGuard(tmp_path), confirmer=Confirmer(auto_yes=True))
    executor = ToolExecutor(registry)
    result = run(executor.execute("run_shell", {"command": "echo pip install fake-pkg"}))
    assert "exit=0" in result


def test_outside_path_via_registry_is_denied(executor, tmp_path):
    result = run(executor.execute("write_file", {"path": str(tmp_path.parent / "escape.txt"), "content": "x"}))
    assert "操作已拒绝" in result
