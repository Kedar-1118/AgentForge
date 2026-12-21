"""Agent 3 — Code Implementation Agent (scaffolds & writes project code)."""

from __future__ import annotations

from pathlib import Path

from completor.agents.base import BaseAgent, safe_write_repo_file
from completor.llm.client import complete_structured
from completor.models import CodeBundle, ProjectState, Stage

BUILD_LOG_ARTIFACT = "03_build_log.md"

CODER_SYSTEM = (
    "You are Agent 3 (Senior Software Engineer). Implement clean, modular, runnable code "
    "strictly following the approved design and task plan. Return a CodeBundle JSON containing "
    "every file path (relative to the project root) and its complete file content."
)


class CoderAgent(BaseAgent):
    stage = Stage.CODE

    def _apply_bundle(self, state: ProjectState, bundle: CodeBundle) -> str:
        target = Path(state.target_dir)
        written: list[str] = []
        for gf in bundle.files:
            safe_write_repo_file(target, gf.path, gf.content)
            written.append(gf.path)

        log_lines = [
            "# Build Log (Agent 3)",
            "",
            f"## Summary\n{bundle.summary}",
            "",
            "## Files Written",
            *[f"- `{p}`" for p in written],
        ]
        if bundle.notes:
            log_lines.extend(["", f"## Notes\n{bundle.notes}"])
        path = self.store.save_artifact(BUILD_LOG_ARTIFACT, "\n".join(log_lines) + "\n", state=state)
        return str(path)

    def run(self, state: ProjectState) -> str:
        design = self.store.read_artifact("02_design.md")
        task_plan = self.store.read_artifact("task_plan.json")
        if not design or not task_plan:
            raise ValueError("Missing 02_design.md or task_plan.json. Complete Stage 2 first.")

        bundle = complete_structured(
            client=self.llm,
            stage=self.stage,
            system_prompt=CODER_SYSTEM,
            user_prompt=f"Approved Design:\n{design}\n\nTask Plan:\n{task_plan}",
            schema=CodeBundle,
            state=state,
        )
        return self._apply_bundle(state, bundle)

    def revise(self, state: ProjectState, feedback: str) -> str:
        self.store.snapshot_artifact(BUILD_LOG_ARTIFACT, label="before_revise")
        design = self.store.read_artifact("02_design.md")
        build_log = self.store.read_artifact(BUILD_LOG_ARTIFACT)
        bundle = complete_structured(
            client=self.llm,
            stage=self.stage,
            system_prompt=CODER_SYSTEM,
            user_prompt=(
                f"Approved Design:\n{design}\n\n"
                f"Previous Build Log:\n{build_log}\n\n"
                f"Fix / Revision Request:\n{feedback}\n\n"
                "Return ONLY the files that need to be created or updated with complete contents."
            ),
            schema=CodeBundle,
            state=state,
        )
        return self._apply_bundle(state, bundle)
