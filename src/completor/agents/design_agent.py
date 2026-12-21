"""Agent 2 — Architecture & Design Agent (02_design.md + task_plan.json)."""

from __future__ import annotations

from completor.agents.base import BaseAgent
from completor.llm.client import complete_structured
from completor.models import ProjectState, Stage, TaskPlan

DESIGN_ARTIFACT = "02_design.md"
TASK_PLAN_ARTIFACT = "task_plan.json"

DESIGN_SYSTEM = (
    "You are Agent 2 (System Architect). Based on the approved project outline, produce "
    "a concrete, build-ready technical design in Markdown covering: Architecture Overview, "
    "Tech Stack, Folder Structure, Data Models/Schemas, API/CLI Contracts, Error Handling, "
    "and a Mermaid architecture diagram."
)

TASK_PLAN_SYSTEM = (
    "You are Agent 2 (System Architect). Convert the approved outline and technical design "
    "into an ordered, machine-readable TaskPlan JSON with setup_commands, test_commands, "
    "and atomic build tasks mapped to target_files and acceptance_criteria."
)


class DesignAgent(BaseAgent):
    stage = Stage.DESIGN

    def _generate_design_and_plan(self, state: ProjectState, extra_feedback: str = "") -> str:
        outline = self.store.read_artifact("01_outline.md")
        if not outline:
            raise ValueError("Missing approved 01_outline.md. Complete Stage 1 first.")

        feedback_block = f"\n\nHuman feedback to address:\n{extra_feedback}" if extra_feedback else ""
        design_resp = self.llm.complete(
            self.stage,
            DESIGN_SYSTEM,
            f"Approved Outline:\n{outline}{feedback_block}",
            state=state,
        )
        design_path = self.store.save_artifact(DESIGN_ARTIFACT, design_resp.content, state=state)

        plan: TaskPlan = complete_structured(
            client=self.llm,
            stage=self.stage,
            system_prompt=TASK_PLAN_SYSTEM,
            user_prompt=(
                f"Approved Outline:\n{outline}\n\n"
                f"Technical Design:\n{design_resp.content}{feedback_block}"
            ),
            schema=TaskPlan,
            state=state,
        )
        self.store.save_artifact(TASK_PLAN_ARTIFACT, plan.model_dump_json(indent=2), state=state)
        return str(design_path)

    def run(self, state: ProjectState) -> str:
        return self._generate_design_and_plan(state)

    def revise(self, state: ProjectState, feedback: str) -> str:
        self.store.snapshot_artifact(DESIGN_ARTIFACT, label="before_revise")
        self.store.snapshot_artifact(TASK_PLAN_ARTIFACT, label="before_revise")
        return self._generate_design_and_plan(state, extra_feedback=feedback)
