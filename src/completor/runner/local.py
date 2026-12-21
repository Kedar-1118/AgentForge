"""Local subprocess runner with explicit user confirmation prompts and timeouts."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

from completor.runner.base import CommandResult

DANGEROUS_SUBSTRINGS = (
    "rm -rf /",
    "format ",
    "del /f /s /q c:\\",
    "shutdown",
    "reboot",
)


def _default_confirm(command: str, cwd: Path) -> bool:
    answer = input(f"\n[Agent 5] Run command in '{cwd}'?\n  > {command}\nAllow? [y/N]: ")
    return answer.strip().lower() in {"y", "yes"}


class LocalSubprocessRunner:
    """Runs commands locally inside target_dir after explicit confirmation."""

    def __init__(
        self,
        allowed_root: Path,
        confirm_fn: Callable[[str, Path], bool] | None = None,
    ) -> None:
        self.allowed_root = allowed_root.resolve()
        self.confirm_fn = confirm_fn or _default_confirm

    def _validate_cwd(self, cwd: Path) -> Path:
        resolved = cwd.resolve()
        try:
            resolved.relative_to(self.allowed_root)
        except ValueError as exc:
            raise ValueError(
                f"Refusing to run outside allowed workspace '{self.allowed_root}': {resolved}"
            ) from exc
        return resolved

    def run(self, command: str, cwd: Path, timeout_seconds: int = 120) -> CommandResult:
        safe_cwd = self._validate_cwd(cwd)
        lowered = command.lower()
        if any(pat in lowered for pat in DANGEROUS_SUBSTRINGS):
            return CommandResult(
                command=command,
                exit_code=1,
                stdout="",
                stderr="Blocked potentially destructive command pattern.",
                skipped=True,
            )

        if not self.confirm_fn(command, safe_cwd):
            return CommandResult(
                command=command,
                exit_code=0,
                stdout="",
                stderr="Command skipped by user.",
                skipped=True,
            )

        try:
            proc = subprocess.run(
                command,
                cwd=str(safe_cwd),
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            return CommandResult(
                command=command,
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
            )
        except subprocess.TimeoutExpired as exc:
            return CommandResult(
                command=command,
                exit_code=124,
                stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                stderr=f"Command timed out after {timeout_seconds}s.",
                timed_out=True,
            )
