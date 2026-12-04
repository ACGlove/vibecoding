"""运行状态：落盘到 <repo>/.agent/state.json，支持 --resume。

对外接口：
- PHASES / RunState / new_run_id() / state_path(repo)
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field

# 阶段顺序即状态机顺序；TEST/REFACTOR 内部可循环，但对外仍按此推进。
# 注意 HUMAN_REVIEW 在 COMMIT 之前：没有审核就绝不提交（D-12）。
PHASES = (
    "PRELOAD",
    "INIT",
    "IMPLEMENT",
    "TEST",
    "REVIEW",
    "REFACTOR",
    "HUMAN_REVIEW",
    "COMMIT",
    "PUBLISH",
    "DONE",
)

PHASE_INDEX = {phase: index for index, phase in enumerate(PHASES)}


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def new_run_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]


class RunState(BaseModel):
    run_id: str = Field(default_factory=new_run_id)
    repo: str
    task: str = ""
    phase: str = "PRELOAD"
    status: str = "running"
    baseline_sha: str | None = None
    commit_sha: str | None = None
    changed_files: list[str] = Field(default_factory=list)
    test_results: list[dict] = Field(default_factory=list)
    tokens_used: int = 0
    started_at: str = Field(default_factory=_now)
    updated_at: str = Field(default_factory=_now)
    error: str | None = None

    def touch(self) -> None:
        self.updated_at = _now()

    def save(self, path: str | Path) -> Path:
        # 先写 .tmp 再 os.replace：中途被 Ctrl-C/断电时不会留下半个 JSON，
        # --resume 读到的要么是旧状态，要么是完整的新状态。
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.touch()
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, target)
        return target

    @classmethod
    def load(cls, path: str | Path) -> "RunState":
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8"))


def state_path(repo: str | Path) -> Path:
    return Path(repo) / ".agent" / "state.json"


__all__ = ["PHASE_INDEX", "PHASES", "RunState", "new_run_id", "state_path"]