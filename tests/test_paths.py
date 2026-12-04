from asyncio import run

import pytest

from src.confirm import Confirmer
from src.tool.paths import PathGuard, SandboxError


def test_inside_repo_resolves(tmp_path):
    guard = PathGuard(tmp_path)
    assert run(guard.resolve("a/b.txt")) == tmp_path / "a" / "b.txt"
    assert run(guard.resolve(tmp_path / "c.txt")) == tmp_path / "c.txt"
    assert guard.contains(tmp_path / "x")
    assert not guard.contains(tmp_path.parent)


def test_outside_without_confirmer_raises(tmp_path):
    guard = PathGuard(tmp_path)
    with pytest.raises(SandboxError):
        run(guard.resolve(tmp_path.parent / "escape.txt"))


def test_outside_denied_by_confirmer(tmp_path):
    guard = PathGuard(tmp_path, Confirmer(no_input=True))
    with pytest.raises(SandboxError):
        run(guard.resolve(tmp_path.parent / "escape.txt", write=True))


def test_outside_approved_by_confirmer(tmp_path):
    guard = PathGuard(tmp_path, Confirmer(auto_yes=True))
    assert run(guard.resolve(tmp_path.parent / "escape.txt", write=True)) == tmp_path.parent / "escape.txt"


def test_relative_returns_repo_path(tmp_path):
    guard = PathGuard(tmp_path)
    assert guard.relative(tmp_path / "src" / "main.py") == "src/main.py"
    assert guard.relative("/etc/passwd") == "/etc/passwd"