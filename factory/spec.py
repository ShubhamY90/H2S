"""Language-neutral description of one generated task (the factory's intermediate form)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class TaskSpec:
    id: str                      # short stable id, e.g. click-bugfix-3fa91c
    repo: str                    # adapter name (click | zod | jsoncpp)
    base_commit: str             # verified baseline commit the task is defined against
    kind: str                    # bugfix | feature | behavior-change
    title: str
    instruction: str             # what the solver sees (instruction.md)
    solution_patch: str          # reference implementation, unified diff (-p1)
    setup_patch: str = ""        # applied on baseline to create the task's starting state
    f2p: list[str] = field(default_factory=list)   # tests that must go fail -> pass
    p2p: list[str] = field(default_factory=list)   # tests that must keep passing
    extra_tests: dict[str, str] = field(default_factory=dict)  # path -> content, added at verify time
    meta: dict = field(default_factory=dict)       # generator, operator, file, function, ai_assisted ...

    def save(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        p = directory / f"{self.id}.json"
        p.write_text(json.dumps(asdict(self), indent=1, sort_keys=True) + "\n")
        return p

    @staticmethod
    def load(path: Path) -> "TaskSpec":
        return TaskSpec(**json.loads(Path(path).read_text()))
