"""Tests for DockerSandboxRunner arg building and safety guards."""

from pathlib import Path

import pytest

from completor.runner.docker import DockerSandboxRunner


def test_docker_args_include_mount_and_network_none(tmp_path: Path) -> None:
    runner = DockerSandboxRunner(allowed_root=tmp_path, image="python:3.11-slim", network_disabled=True)
    args = runner.build_docker_args("pytest -q", cwd=tmp_path)
    assert args[:3] == ["docker", "run", "--rm"]
    assert "--network" in args and "none" in args
    assert "python:3.11-slim" in args
    assert args[-1] == "pytest -q"


def test_docker_runner_blocks_escape_outside_workspace(tmp_path: Path) -> None:
    runner = DockerSandboxRunner(allowed_root=tmp_path)
    with pytest.raises(ValueError, match="outside allowed workspace"):
        runner.build_docker_args("ls", cwd=tmp_path.parent)


def test_docker_runner_handles_missing_docker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("completor.runner.docker.shutil.which", lambda _: None)
    runner = DockerSandboxRunner(allowed_root=tmp_path, confirm_fn=lambda cmd, cwd, img: True)
    res = runner.run("pytest", cwd=tmp_path)
    assert res.skipped is True
    assert "not found" in res.stderr.lower()
