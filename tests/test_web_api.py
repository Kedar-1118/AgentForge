"""Tests for the FastAPI Web UI backend endpoints."""

from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")
testclient = pytest.importorskip("fastapi.testclient")

from completor.models import ProjectState, Stage  # noqa: E402
from completor.store import ArtifactStore  # noqa: E402
from completor.web import create_app  # noqa: E402


def test_web_api_state_artifacts_config_and_gates(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    state = ProjectState(project_name="web-demo", idea="notes app", target_dir=str(tmp_path))
    store.save_state(state)
    store.save_artifact("01_outline.md", "# Initial Outline", state=state)

    client = testclient.TestClient(create_app(tmp_path))

    # Home HTML loads
    home = client.get("/")
    assert home.status_code == 200
    assert "Multi-Agent Project Completor" in home.text

    # State endpoint
    st = client.get("/api/state")
    assert st.status_code == 200
    payload = st.json()
    assert payload["initialized"] is True
    assert "01_outline.md" in payload["artifacts"]
    assert "security" in payload["extension_stages"]

    # Artifact read & inline edit
    read = client.get("/api/artifacts/01_outline.md")
    assert read.status_code == 200
    assert read.json()["content"] == "# Initial Outline"

    upd = client.put("/api/artifacts/01_outline.md", json={"content": "# Edited Outline"})
    assert upd.status_code == 200
    assert store.read_artifact("01_outline.md") == "# Edited Outline"

    # Per-agent LLM config update
    llm_upd = client.put(
        "/api/config/agent",
        json={"stage": "code", "provider": "anthropic", "model": "claude-sonnet-4-20250514"},
    )
    assert llm_upd.status_code == 200
    assert llm_upd.json()["llm"]["provider"] == "anthropic"

    # Gate approve advances outline -> design
    ap = client.post("/api/gate/approve")
    assert ap.status_code == 200
    assert ap.json()["current_stage"] == Stage.DESIGN.value

    # Gate jump moves back to outline and marks design stale
    jp = client.post("/api/gate/jump", json={"stage": "outline"})
    assert jp.status_code == 200
    assert jp.json()["current_stage"] == Stage.OUTLINE.value
    assert store.load_state().stage_status[Stage.DESIGN] == "stale"
