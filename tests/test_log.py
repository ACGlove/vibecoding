import json
import os

from src.log import EventLogger, prune_runs, redact, redact_text


def test_redact_text_masks_keys():
    assert "sk-" not in redact_text("key=sk-1234567890abcdef")
    assert "ghp_" not in redact_text("token ghp_abcdefghijklmnopqrst")
    assert "secret-token" not in redact_text("Authorization: Bearer secret-token")


def test_redact_masks_sensitive_keys_recursively():
    data = redact({"api_key": "x", "nested": [{"token": "y"}], "path": "ok"})
    assert data["api_key"] == "***"
    assert data["nested"][0]["token"] == "***"
    assert data["path"] == "ok"


def test_event_logger_writes_jsonl(tmp_path):
    target = tmp_path / "logs" / "run1.jsonl"
    logger = EventLogger(target, run_id="run1", console=False)
    logger.event("tool_call", phase="IMPLEMENT", step=3, data={"tool": "read_file", "api_key": "sk-abc123456789"})
    logger.close()

    lines = target.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["run_id"] == "run1"
    assert payload["phase"] == "IMPLEMENT"
    assert payload["step"] == 3
    assert payload["event"] == "tool_call"
    assert payload["data"]["api_key"] == "***"
    assert "ts" in payload and "level" in payload


def test_prune_runs_keeps_newest(tmp_path):
    for index in range(4):
        path = tmp_path / f"run{index}.jsonl"
        path.write_text("{}", encoding="utf-8")
        os.utime(path, (index, index))
    removed = prune_runs(tmp_path, keep=2)
    assert {path.name for path in removed} == {"run0.jsonl", "run1.jsonl"}
    assert sorted(path.name for path in tmp_path.glob("*.jsonl")) == ["run2.jsonl", "run3.jsonl"]


def test_prune_runs_keep_zero_is_noop(tmp_path):
    (tmp_path / "a.jsonl").write_text("{}", encoding="utf-8")
    assert prune_runs(tmp_path, keep=0) == []
    assert (tmp_path / "a.jsonl").exists()