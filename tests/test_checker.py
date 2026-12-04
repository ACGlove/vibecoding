from asyncio import run

import pytest

from src.agent.executor import ToolArgumentChecker, ToolArgumentError, ToolExecutor
from src.confirm import Confirmer
from src.tool import build_builtin_registry
from src.tool.paths import PathGuard

SCHEMA = {
    "type": "object",
    "properties": {
        "path": {"type": "string"},
        "limit": {"type": "integer"},
        "mode": {"type": "string", "enum": ["fast", "slow"]},
    },
    "required": ["path"],
    "additionalProperties": False,
}


def test_parses_json_and_drops_null_optionals():
    checked = ToolArgumentChecker().check("t", SCHEMA, '{"path": "a.py", "limit": null}')
    assert checked == {"path": "a.py"}


def test_rejects_invalid_arguments():
    checker = ToolArgumentChecker()
    cases = [
        ({}, "缺少必填参数"),
        ({"path": 3}, "类型错误"),
        ({"path": "a", "extra": 1}, "不支持的参数"),
        ({"path": "a", "mode": "turbo"}, "必须是"),
        ("{oops", "JSON"),
        (["not", "object"], "JSON 对象"),
    ]
    for arguments, message in cases:
        with pytest.raises(ToolArgumentError, match=message):
            checker.check("t", SCHEMA, arguments)


def test_executor_reports_bad_arguments_as_text(tmp_path):
    registry = build_builtin_registry(PathGuard(tmp_path), confirmer=Confirmer(no_input=True))
    executor = ToolExecutor(registry)
    assert "缺少必填参数" in run(executor.execute("read_file", {}))
    assert "类型错误" in run(executor.execute("read_file", {"path": 3}))
    assert "不支持的参数" in run(executor.execute("list_dir", {"path": ".", "depth": 2, "nope": 1}))