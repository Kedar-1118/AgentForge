"""Abstract SandboxRunner protocol so Docker or remote runners can swap in later."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass
class CommandResult:
    command: str
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    skipped: bool = False

    @property
    def ok(self) -> bool:
        return not self.skipped and not self.timed_out and self.exit_code == 0


class SandboxRunner(Protocol):
    def run(self, command: str, cwd: Path, timeout_seconds: int = 120) -> CommandResult: ...
