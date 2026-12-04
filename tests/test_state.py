from src.memory.state import PHASES, RunState, new_run_id, state_path


def test_state_roundtrip(tmp_path):
    state = RunState(repo=str(tmp_path), task="修 bug", changed_files=["a.py"])
    target = state_path(tmp_path)
    state.save(target)

    loaded = RunState.load(target)
    assert loaded.run_id == state.run_id
    assert loaded.task == "修 bug"
    assert loaded.changed_files == ["a.py"]
    assert loaded.phase == "PRELOAD"
    assert loaded.updated_at == state.updated_at
    assert not target.with_name(target.name + ".tmp").exists()


def test_phase_order():
    assert PHASES[0] == "PRELOAD"
    assert PHASES.index("HUMAN_REVIEW") < PHASES.index("COMMIT") < PHASES.index("PUBLISH")
    assert PHASES[-1] == "DONE"


def test_new_run_id_unique():
    assert new_run_id() != new_run_id()