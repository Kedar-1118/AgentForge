"""Agent 4 — Test Case Generator Agent (tests + 04_test_matrix.md)."""

from __future__ import annotations

from pathlib import Path

from completor.agents.base import BaseAgent, safe_write_repo_file
from completor.llm.client import complete_structured
from completor.models import CodeBundle, ProjectState, Stage

TEST_MATRIX_ARTIFACT = "04_test_matrix.md"

TEST_GEN_SYSTEM = (
    "You are Agent 4 (QA Engineer). Generate comprehensive automated tests covering "
    "happy paths, edge cases, invalid inputs, and boundary conditions mapped to the "
    "acceptance criteria in the outline. Return a CodeBundle JSON containing test files "
    "and put a Markdown requirement-to-test traceability table in `notes`."
)


class TestAgent(BaseAgent):
    stage = Stage.TEST_GEN

    def _apply_tests(self, state: ProjectState, bundle: CodeBundle) -> str:
        target = Path(state.target_dir)
        written: list[str] = []
        for gf in bundle.files:
            safe_write_repo_file(target, gf.path, gf.content)
            written.append(gf.path)

        matrix = "\n".join(
            [
                "# Test Traceability Matrix (Agent 4)",
                "",
                f"## Summary\n{bundle.summary}",
                "",
                "## Test Files Written",
                *[f"- `{p}`" for p in written],
                "",
                "## Traceability",
                bundle.notes or "(No traceability table provided.)",
            ]
        )
        path = self.store.save_artifact(TEST_MATRIX_ARTIFACT, matrix + "\n", state=state)
        return str(path)

    def run(self, state: ProjectState) -> str:
        outline = self.store.read_artifact("01_outline.md")
        design = self.store.read_artifact("02_design.md")
        build_log = self.store.read_artifact("03_build_log.md")
        bundle = complete_structured(
            client=self.llm,
            stage=self.stage,
            system_prompt=TEST_GEN_SYSTEM,
            user_prompt=(
                f"Outline & Acceptance Criteria:\n{outline}\n\n"
                f"Design:\n{design}\n\n"
                f"Build Log:\n{build_log}"
            ),
            schema=CodeBundle,
            state=state,
        )
        return self._apply_tests(state, bundle)

    def revise(self, state: ProjectState, feedback: str) -> str:
        self.store.snapshot_artifact(TEST_MATRIX_ARTIFACT, label="before_revise")
        matrix = self.store.read_artifact(TEST_MATRIX_ARTIFACT)
        bundle = complete_structured(
            client=self.llm,
            stage=self.stage,
            system_prompt=TEST_GEN_SYSTEM,
            user_prompt=(
                f"Previous Test Matrix:\n{matrix}\n\n"
                f"Human / Verifier Feedback:\n{feedback}\n\n"
                "Return updated or new test files and an updated traceability table in `notes`."
            ),
            schema=CodeBundle,
            state=state,
        )
        return self._apply_tests(state, bundle)
