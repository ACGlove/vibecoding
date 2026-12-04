from asyncio import run

from src.agent.executor import ToolCallRecorder, ToolExecutor
from src.confirm import Confirmer
from src.tool import build_builtin_registry
from src.tool.paths import PathGuard


def test_counts_consecutive_failures_and_escalates():
    recorder = ToolCallRecorder(max_retries=2)
    assert recorder.record_failure("read_file", "文件不存在") == "错误：文件不存在"
    second = recorder.record_failure("read_file", "文件不存在")
    assert "连续失败 2 次" in second
    assert "重试上限" in second
    assert recorder.failure_count("read_file") == 2


def test_counters_are_per_tool_and_success_resets():
    recorder = ToolCallRecorder()
    recorder.record_failure("read_file", "x")
    recorder.record_failure("read_file", "x")
    assert recorder.failure_count("read_file") == 2
    assert recorder.failure_count("write_file") == 0

    recorder.record_success("read_file")
    assert recorder.failure_count("read_file") == 0

    recorder.record_failure("read_file", "x")
    assert recorder.failure_count("read_file") == 1


def test_executor_records_checker_and_handler_failures(tmp_path):
    registry = build_builtin_registry(PathGuard(tmp_path), confirmer=Confirmer(no_input=True))
    executor = ToolExecutor(registry)

    run(executor.execute("read_file", {}))
    run(executor.execute("read_file", {"path": 3}))
    assert executor.recorder.failure_count("read_file") == 2
    assert "已达重试上限" in run(executor.execute("read_file", {}))

    (tmp_path / "a.txt").write_text("hi")
    assert "hi" in run(executor.execute("read_file", {"path": "a.txt"}))
    assert executor.recorder.failure_count("read_file") == 0