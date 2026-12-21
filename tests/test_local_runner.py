"""Tests for LocalSubprocessRunner confirmation prompts, scoping, and safety checks."""

from pathlib import Path

import pytest

from completor.runner.local import LocalSubprocessRunner


def test_runner_skips_when_user_denies(tmp_path: Path) -> None:
    runner = LocalSubprocessRunner(allowed_root=tmp_path, confirm_fn=lambda cmd, cwd: False)
    res = runner.run("echo hello", cwd=tmp_path)
    assert res.skipped is True
    assert not res.ok


def test_runner_executes_when_user_approves(tmp_path: Path) -> None:
    runner = LocalSubprocessRunner(allowed_root=tmp_path, confirm_fn=lambda cmd, cwd: True)
    res = runner.run("echo hello", cwd=tmp_path)
    assert res.ok
    assert "hello" in res.stdout


def test_runner_blocks_escape_outside_workspace(tmp_path: Path) -> None:
    runner = LocalSubprocessRunner(allowed_root=tmp_path, confirm_fn=lambda cmd, cwd: True)
    with pytest.raises(ValueError, match="outside allowed workspace"):
        runner.run("echo nope", cwd=tmp_path.parent)
