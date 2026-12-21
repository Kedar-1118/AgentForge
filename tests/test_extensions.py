"""Tests for optional extension agents (Agent 6: Security, Agent 7: Docs)."""

import json
from pathlib import Path

from completor.agents import DocsAgent, SecurityAgent
from completor.llm.client import LLMResponse
from completor.models import ProjectState
from completor.store import ArtifactStore


class StubLLM:
    def __init__(self, reply: str) -> None:
        self.reply = reply

    def validate_stage(self, stage):
        return None

    def complete(self, stage, system_prompt, user_prompt, state=None, json_mode=False):
        return LLMResponse(content=self.reply, provider_model="stub:model")


def test_security_agent_writes_report(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    state = ProjectState(project_name="demo", idea="api", target_dir=str(tmp_path))
    store.save_state(state)
    store.save_artifact("02_design.md", "# Design", state=state)

    agent = SecurityAgent(StubLLM("# Security Report\n- No critical issues."), store)  # type: ignore[arg-type]
    out = agent.run(state)
    assert Path(out).exists()
    assert "No critical issues" in store.read_artifact("06_security_report.md")


def test_docs_agent_writes_repo_files_and_log(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    state = ProjectState(project_name="demo", idea="api", target_dir=str(tmp_path))
    store.save_state(state)

    payload = json.dumps(
        {
            "summary": "Added README and Dockerfile",
            "files": [
                {"path": "README.md", "content": "# Demo\n"},
                {"path": "Dockerfile", "content": "FROM python:3.11-slim\n"},
            ],
            "notes": "Ready for CI.",
        }
    )
    agent = DocsAgent(StubLLM(payload), store)  # type: ignore[arg-type]
    out = agent.run(state)
    assert Path(out).exists()
    assert (tmp_path / "README.md").read_text(encoding="utf-8") == "# Demo\n"
    assert (tmp_path / "Dockerfile").exists()
    assert "Added README and Dockerfile" in store.read_artifact("07_docs_log.md")
