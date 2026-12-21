"""Agent 7 — Documentation & DevOps Agent (README, Dockerfile, CI + 07_docs_log.md)."""

from __future__ import annotations

from pathlib import Path

from completor.agents.base import BaseAgent, safe_write_repo_file
from completor.agents.docs.prompts import DOCS_SYSTEM
from completor.llm.client import complete_structured
from completor.models import CodeBundle, ProjectState, Stage

DOCS_LOG_ARTIFACT = "07_docs_log.md"


class DocsAgent(BaseAgent):
    stage = Stage.DOCS

    def _apply_bundle(self, state: ProjectState, bundle: CodeBundle) -> str:
        target = Path(state.target_dir)
        written: list[str] = []
        for gf in bundle.files:
            safe_write_repo_file(target, gf.path, gf.content)
            written.append(gf.path)

        lines = [
            "# Documentation & DevOps Log (Agent 7)",
            "",
            f"## Summary\n{bundle.summary}",
            "",
            "## Files Written",
            *[f"- `{p}`" for p in written],
        ]
        if bundle.notes:
            lines.extend(["", f"## Notes\n{bundle.notes}"])
        path = self.store.save_artifact(DOCS_LOG_ARTIFACT, "\n".join(lines) + "\n", state=state)
        return str(path)

    def run(self, state: ProjectState) -> str:
        outline = self.store.read_artifact("01_outline.md")
        design = self.store.read_artifact("02_design.md")
        build_log = self.store.read_artifact("03_build_log.md")
        bundle = complete_structured(
            client=self.llm,
            stage=self.stage,
            system_prompt=DOCS_SYSTEM,
            user_prompt=(
                f"Project: {state.project_name}\n\n"
                f"Outline:\n{outline}\n\n"
                f"Design:\n{design}\n\n"
                f"Build Log:\n{build_log}"
            ),
            schema=CodeBundle,
            state=state,
        )
        return self._apply_bundle(state, bundle)

    def revise(self, state: ProjectState, feedback: str) -> str:
        self.store.snapshot_artifact(DOCS_LOG_ARTIFACT, label="before_revise")
        prev = self.store.read_artifact(DOCS_LOG_ARTIFACT)
        bundle = complete_structured(
            client=self.llm,
            stage=self.stage,
            system_prompt=DOCS_SYSTEM,
            user_prompt=(
                f"Previous Docs Log:\n{prev}\n\n"
                f"Revision Feedback:\n{feedback}\n\n"
                "Return updated documentation/DevOps files."
            ),
            schema=CodeBundle,
            state=state,
        )
        return self._apply_bundle(state, bundle)
