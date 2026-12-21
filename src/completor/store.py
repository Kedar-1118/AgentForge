"""Atomic persistence for .completor/ state, artifacts, and revision history."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from completor.models import AGENT_STAGES, ProjectState, Stage


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(content, encoding="utf-8")
    tmp_path.replace(path)


class ArtifactStore:
    """Manages versioned .completor/ state and artifact files."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.completor_dir = self.root_dir / ".completor"
        self.artifacts_dir = self.completor_dir / "artifacts"
        self.history_dir = self.completor_dir / "history"
        self.state_path = self.completor_dir / "state.json"

    def ensure_dirs(self) -> None:
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.history_dir.mkdir(parents=True, exist_ok=True)

    def exists(self) -> bool:
        return self.state_path.exists()

    def save_state(self, state: ProjectState) -> None:
        self.ensure_dirs()
        state.touch()
        _atomic_write_text(self.state_path, state.model_dump_json(indent=2))

    def load_state(self) -> ProjectState:
        if not self.state_path.exists():
            raise FileNotFoundError(f"No project state found at {self.state_path}. Run `completor init` first.")
        data = json.loads(self.state_path.read_text(encoding="utf-8"))
        return ProjectState.model_validate(data)

    def artifact_path(self, name: str) -> Path:
        return self.artifacts_dir / name

    def save_artifact(self, name: str, content: str, state: ProjectState | None = None) -> Path:
        """Write an artifact atomically and optionally register it in state."""
        self.ensure_dirs()
        path = self.artifact_path(name)
        _atomic_write_text(path, content)
        if state is not None:
            key = Path(name).stem
            state.active_artifacts[key] = str(path.relative_to(self.root_dir))
            self.save_state(state)
        return path

    def read_artifact(self, name: str, default: str = "") -> str:
        path = self.artifact_path(name)
        if not path.exists():
            return default
        return path.read_text(encoding="utf-8")

    def snapshot_artifact(self, name: str, label: str = "snapshot") -> Path | None:
        """Copy the current artifact into .completor/history/ with a UTC timestamp."""
        src = self.artifact_path(name)
        if not src.exists():
            return None
        self.ensure_dirs()
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dest = self.history_dir / f"{ts}_{label}_{src.name}"
        shutil.copy2(src, dest)
        return dest

    def mark_downstream_stale(self, state: ProjectState, target_stage: Stage) -> None:
        """Reset target_stage to pending and mark all later stages as stale."""
        if target_stage not in AGENT_STAGES:
            return
        idx = AGENT_STAGES.index(target_stage)
        state.stage_status[target_stage] = "pending"
        for stage in AGENT_STAGES[idx + 1 :]:
            state.stage_status[stage] = "stale"
        state.current_stage = target_stage
        self.save_state(state)
