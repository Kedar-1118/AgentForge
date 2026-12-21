"""Tests for ArtifactStore atomic writes, snapshots, and stale invalidation."""

from pathlib import Path

from completor.models import ProjectState, Stage
from completor.store import ArtifactStore


def test_state_and_artifact_roundtrip(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    state = ProjectState(project_name="demo", idea="todo cli", target_dir=str(tmp_path))
    store.save_state(state)
    store.save_artifact("01_outline.md", "# Outline", state=state)

    loaded = store.load_state()
    assert loaded.project_name == "demo"
    assert store.read_artifact("01_outline.md") == "# Outline"
    assert "01_outline" in loaded.active_artifacts

    snap = store.snapshot_artifact("01_outline.md", label="approved")
    assert snap is not None and snap.exists()


def test_mark_downstream_stale(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    state = ProjectState(project_name="demo", idea="todo cli", target_dir=str(tmp_path))
    for s in [Stage.OUTLINE, Stage.DESIGN, Stage.CODE]:
        state.stage_status[s] = "approved"
    store.save_state(state)

    store.mark_downstream_stale(state, Stage.DESIGN)
    assert state.current_stage == Stage.DESIGN
    assert state.stage_status[Stage.OUTLINE] == "approved"
    assert state.stage_status[Stage.DESIGN] == "pending"
    assert state.stage_status[Stage.CODE] == "stale"
    assert state.stage_status[Stage.TEST_GEN] == "stale"
    assert state.stage_status[Stage.VERIFY] == "stale"
