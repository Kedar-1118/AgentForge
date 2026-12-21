"""Deterministic state machine orchestrator with HIL gates and bounded retry loops."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from completor.agents.base import BaseAgent
from completor.agents.verifier_agent import VerifierAgent
from completor.models import (
    AGENT_STAGES,
    FailureCategory,
    GateAction,
    ProjectState,
    Stage,
)
from completor.store import ArtifactStore


@dataclass
class GateDecision:
    action: GateAction
    feedback: str = ""
    jump_to: Stage | None = None


class GateHandler(Protocol):
    def prompt_gate(self, stage: Stage, artifact_path: str, state: ProjectState) -> GateDecision: ...


class Orchestrator:
    """Drives Agents 1..5 in order while pausing at every HIL gate."""

    def __init__(
        self,
        store: ArtifactStore,
        agents: dict[Stage, BaseAgent],
        gate_handler: GateHandler,
    ) -> None:
        self.store = store
        self.agents = agents
        self.gate_handler = gate_handler

    def _next_stage(self, stage: Stage) -> Stage:
        idx = AGENT_STAGES.index(stage)
        if idx + 1 < len(AGENT_STAGES):
            return AGENT_STAGES[idx + 1]
        return Stage.DONE

    def _try_auto_route_failure(self, state: ProjectState) -> Stage | None:
        """Return target stage for bounded auto-fix, or None to escalate to human."""
        verifier = self.agents.get(Stage.VERIFY)
        if not isinstance(verifier, VerifierAgent) or verifier.last_report is None:
            return None
        report = verifier.last_report
        if report.passed or not report.failures:
            return None

        categories = {f.category for f in report.failures}
        if FailureCategory.DESIGN_FLAW in categories or FailureCategory.ENV_ISSUE in categories:
            return None

        feedback = "\n".join(
            f"- [{f.category.value}] {f.summary} | Files: {', '.join(f.affected_files)} | Fix: {f.suggested_fix}"
            for f in report.failures
        )

        if FailureCategory.CODE_BUG in categories:
            if state.retry_counts.get("verify_to_code", 0) >= state.max_retries:
                return None
            state.retry_counts["verify_to_code"] = state.retry_counts.get("verify_to_code", 0) + 1
            self.store.save_state(state)
            self.agents[Stage.CODE].revise(state, feedback)
            return Stage.VERIFY

        if FailureCategory.TEST_BUG in categories:
            if state.retry_counts.get("verify_to_test", 0) >= state.max_retries:
                return None
            state.retry_counts["verify_to_test"] = state.retry_counts.get("verify_to_test", 0) + 1
            self.store.save_state(state)
            self.agents[Stage.TEST_GEN].revise(state, feedback)
            return Stage.VERIFY

        return None

    def run_until_done(self) -> ProjectState:
        state = self.store.load_state()
        while state.current_stage != Stage.DONE:
            stage = state.current_stage
            agent = self.agents[stage]

            state.stage_status[stage] = "in_progress"
            self.store.save_state(state)
            artifact_path = agent.run(state)

            if stage == Stage.VERIFY:
                auto_next = self._try_auto_route_failure(state)
                if auto_next is not None:
                    state.current_stage = auto_next
                    self.store.save_state(state)
                    continue

            while True:
                decision = self.gate_handler.prompt_gate(stage, artifact_path, state)
                if decision.action == GateAction.APPROVE:
                    self.store.snapshot_artifact(artifact_path.split("/")[-1].split("\\")[-1], label="approved")
                    state.stage_status[stage] = "approved"
                    state.current_stage = self._next_stage(stage)
                    self.store.save_state(state)
                    break
                if decision.action == GateAction.EDIT:
                    self.store.save_state(state)
                    continue
                if decision.action == GateAction.REVISE:
                    artifact_path = agent.revise(state, decision.feedback)
                    continue
                if decision.action == GateAction.JUMP_BACK and decision.jump_to is not None:
                    self.store.mark_downstream_stale(state, decision.jump_to)
                    break
        return state
