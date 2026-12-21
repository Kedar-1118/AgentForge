"""FastAPI backend for the Multi-Agent Project Completor Web UI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from completor.agents import DocsAgent, SecurityAgent
from completor.config import DEFAULT_API_KEY_ENV, load_config, save_config, set_agent_llm
from completor.llm import LiteLLMClient
from completor.models import (
    AGENT_STAGES,
    ALL_AGENT_STAGES,
    EXTENSION_STAGES,
    ProviderName,
    Stage,
)
from completor.store import ArtifactStore

STATIC_DIR = Path(__file__).parent / "static"


class ArtifactUpdateRequest(BaseModel):
    content: str


class AgentLLMUpdateRequest(BaseModel):
    stage: Stage
    provider: ProviderName
    model: str
    api_key_env: str | None = None
    base_url: str | None = None
    temperature: float | None = None


class JumpRequest(BaseModel):
    stage: Stage


class ExtensionRunRequest(BaseModel):
    stage: Stage


def _safe_artifact_name(name: str) -> str:
    if "/" in name or "\\" in name or ".." in name:
        raise HTTPException(status_code=400, detail="Invalid artifact name.")
    return name


def create_app(root_dir: Path | None = None) -> FastAPI:
    """Create a FastAPI app bound to a specific project workspace."""
    workspace = (root_dir or Path.cwd()).resolve()
    app = FastAPI(title="Multi-Agent Project Completor", version="0.2.0")

    def get_store() -> ArtifactStore:
        return ArtifactStore(workspace)

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html_path = STATIC_DIR / "index.html"
        return HTMLResponse(html_path.read_text(encoding="utf-8"))

    @app.get("/api/state")
    def api_state() -> dict[str, Any]:
        store = get_store()
        cfg = load_config(base_dir=workspace)
        state = store.load_state() if store.exists() else None
        artifacts = (
            sorted(p.name for p in store.artifacts_dir.iterdir() if p.is_file())
            if store.artifacts_dir.exists()
            else []
        )
        llm_routing = {
            stage.value: {
                **cfg.for_stage(stage).model_dump(),
                "resolved_key_env": cfg.for_stage(stage).api_key_env
                or DEFAULT_API_KEY_ENV.get(cfg.for_stage(stage).provider),
            }
            for stage in ALL_AGENT_STAGES
        }
        return {
            "workspace": str(workspace),
            "initialized": state is not None,
            "state": state.model_dump(mode="json") if state else None,
            "core_stages": [s.value for s in AGENT_STAGES],
            "extension_stages": [s.value for s in EXTENSION_STAGES],
            "artifacts": artifacts,
            "llm_routing": llm_routing,
        }

    @app.get("/api/artifacts/{name}")
    def api_read_artifact(name: str) -> dict[str, str]:
        safe_name = _safe_artifact_name(name)
        store = get_store()
        path = store.artifact_path(safe_name)
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"Artifact '{safe_name}' not found.")
        return {"name": safe_name, "content": path.read_text(encoding="utf-8")}

    @app.put("/api/artifacts/{name}")
    def api_update_artifact(name: str, body: ArtifactUpdateRequest) -> dict[str, str]:
        safe_name = _safe_artifact_name(name)
        store = get_store()
        state = store.load_state() if store.exists() else None
        store.snapshot_artifact(safe_name, label="before_web_edit")
        store.save_artifact(safe_name, body.content, state=state)
        return {"status": "saved", "name": safe_name}

    @app.put("/api/config/agent")
    def api_update_agent_llm(body: AgentLLMUpdateRequest) -> dict[str, Any]:
        if body.stage not in ALL_AGENT_STAGES:
            raise HTTPException(status_code=400, detail=f"Invalid agent stage: {body.stage}")
        cfg = load_config(base_dir=workspace)
        updated = set_agent_llm(
            cfg,
            body.stage,
            body.provider,
            body.model,
            api_key_env=body.api_key_env,
            base_url=body.base_url,
            temperature=body.temperature,
        )
        path = save_config(updated, base_dir=workspace)
        return {
            "status": "updated",
            "stage": body.stage.value,
            "llm": updated.for_stage(body.stage).model_dump(),
            "config_path": str(path),
        }

    @app.post("/api/gate/approve")
    def api_approve() -> dict[str, Any]:
        store = get_store()
        if not store.exists():
            raise HTTPException(status_code=404, detail="Project not initialized.")
        state = store.load_state()
        cur = state.current_stage
        if cur not in AGENT_STAGES:
            return {"status": "noop", "current_stage": cur.value}
        state.stage_status[cur] = "approved"
        idx = AGENT_STAGES.index(cur)
        state.current_stage = AGENT_STAGES[idx + 1] if idx + 1 < len(AGENT_STAGES) else Stage.DONE
        store.save_state(state)
        return {"status": "approved", "current_stage": state.current_stage.value}

    @app.post("/api/gate/jump")
    def api_jump(body: JumpRequest) -> dict[str, Any]:
        store = get_store()
        if not store.exists():
            raise HTTPException(status_code=404, detail="Project not initialized.")
        if body.stage not in AGENT_STAGES:
            raise HTTPException(status_code=400, detail=f"Cannot jump to stage: {body.stage}")
        state = store.load_state()
        store.mark_downstream_stale(state, body.stage)
        return {"status": "jumped", "current_stage": state.current_stage.value}

    @app.post("/api/extensions/run")
    def api_run_extension(body: ExtensionRunRequest) -> dict[str, Any]:
        store = get_store()
        if not store.exists():
            raise HTTPException(status_code=404, detail="Project not initialized.")
        state = store.load_state()
        cfg = load_config(base_dir=workspace)
        llm = LiteLLMClient(cfg)

        if body.stage == Stage.SECURITY:
            agent = SecurityAgent(llm, store)
        elif body.stage == Stage.DOCS:
            agent = DocsAgent(llm, store)
        else:
            raise HTTPException(status_code=400, detail="Only 'security' and 'docs' extensions are supported.")

        try:
            artifact_path = agent.run(state)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"status": "completed", "stage": body.stage.value, "artifact_path": artifact_path}

    return app
