"""Docker-based SandboxRunner for isolated verification runs."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from completor.runner.base import CommandResult


def _default_confirm(command: str, cwd: Path, image: str) -> bool:
    answer = input(f"\n[Agent 5 / Docker:{image}] Run in '/workspace' (mounted from '{cwd}')?\n  > {command}\nAllow? [y/N]: ")
    return answer.strip().lower() in {"y", "yes"}


class DockerSandboxRunner:
    """Executes verification commands inside an ephemeral Docker container."""

    def __init__(
        self,
        allowed_root: Path,
        image: str = "python:3.11-slim",
        network_disabled: bool = True,
        confirm_fn: Callable[[str, Path, str], bool] | None = None,
    ) -> None:
        self.allowed_root = allowed_root.resolve()
        self.image = image
        self.network_disabled = network_disabled
        self.confirm_fn = confirm_fn or _default_confirm

    def _validate_cwd(self, cwd: Path) -> Path:
        resolved = cwd.resolve()
        try:
            resolved.relative_to(self.allowed_root)
        except ValueError as exc:
            raise ValueError(
                f"Refusing to mount directory outside allowed workspace '{self.allowed_root}': {resolved}"
            ) from exc
        return resolved

    def build_docker_args(self, command: str, cwd: Path) -> list[str]:
        safe_cwd = self._validate_cwd(cwd)
        args = [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{safe_cwd}:/workspace",
            "-w",
            "/workspace",
        ]
        if self.network_disabled:
            args.extend(["--network", "none"])
        args.extend([self.image, "sh", "-lc", command])
        return args

    def run(self, command: str, cwd: Path, timeout_seconds: int = 120) -> CommandResult:
        safe_cwd = self._validate_cwd(cwd)
        if shutil.which("docker") is None:
            return CommandResult(
                command=command,
                exit_code=127,
                stdout="",
                stderr="Docker executable not found on PATH. Install Docker or use --runner local.",
                skipped=True,
            )

        if not self.confirm_fn(command, safe_cwd, self.image):
            return CommandResult(
                command=command,
                exit_code=0,
                stdout="",
                stderr="Docker command skipped by user.",
                skipped=True,
            )

        docker_cmd = self.build_docker_args(command, safe_cwd)
        try:
            proc = subprocess.run(
                docker_cmd,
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
                stderr=f"Docker command timed out after {timeout_seconds}s.",
                timed_out=True,
            )
