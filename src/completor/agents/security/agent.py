"""Agent 6 — Security & Code Review Agent (06_security_report.md)."""

from __future__ import annotations

from completor.agents.base import BaseAgent
from completor.agents.security.prompts import SECURITY_SYSTEM
from completor.models import ProjectState, Stage

SECURITY_REPORT_ARTIFACT = "06_security_report.md"


class SecurityAgent(BaseAgent):
    stage = Stage.SECURITY

    def _build_context(self, state: ProjectState) -> str:
        design = self.store.read_artifact("02_design.md")
        build_log = self.store.read_artifact("03_build_log.md")
        verification = self.store.read_artifact("05_verification_report.md")
        return (
            f"Project: {state.project_name}\n\n"
            f"Design:\n{design}\n\n"
            f"Build Log:\n{build_log}\n\n"
            f"Verification Report:\n{verification}"
        )

    def run(self, state: ProjectState) -> str:
        resp = self.llm.complete(self.stage, SECURITY_SYSTEM, self._build_context(state), state=state)
        path = self.store.save_artifact(SECURITY_REPORT_ARTIFACT, resp.content, state=state)
        return str(path)

    def revise(self, state: ProjectState, feedback: str) -> str:
        current = self.store.read_artifact(SECURITY_REPORT_ARTIFACT)
        self.store.snapshot_artifact(SECURITY_REPORT_ARTIFACT, label="before_revise")
        resp = self.llm.complete(
            self.stage,
            SECURITY_SYSTEM,
            f"Current Security Report:\n{current}\n\nFeedback:\n{feedback}",
            state=state,
        )
        path = self.store.save_artifact(SECURITY_REPORT_ARTIFACT, resp.content, state=state)
        return str(path)
