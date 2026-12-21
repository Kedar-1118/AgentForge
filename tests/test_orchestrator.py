"""Tests for Orchestrator state transitions, HIL gates, and bounded auto-fix loops."""

from pathlib import Path

from completor.agents.base import BaseAgent
from completor.agents.verifier_agent import VerifierAgent
from completor.llm.client import LLMResponse
from completor.models import (
    FailureCategory,
    FailureItem,
    GateAction,
    ProjectState,
    Stage,
    VerificationReport,
)
from completor.orchestrator import GateDecision, Orchestrator
from completor.runner.base import CommandResult
from completor.store import ArtifactStore


class FakeAgent(BaseAgent):
    def __init__(self, stage: Stage, store: ArtifactStore) -> None:
        super().__init__(llm=None, store=store)  # type: ignore[arg-type]
        self.stage = stage
        self.runs = 0
        self.revisions = 0

    def run(self, state: ProjectState) -> str:
        self.runs += 1
        return str(self.store.save_artifact(f"{self.stage.value}.md", f"v{self.runs}", state=state))

    def revise(self, state: ProjectState, feedback: str) -> str:
        self.revisions += 1
        return str(self.store.save_artifact(f"{self.stage.value}.md", f"rev{self.revisions}:{feedback}", state=state))


class FakeLLM:
    def validate_stage(self, stage: Stage):
        return None

    def complete(self, stage, system_prompt, user_prompt, state=None, json_mode=False):
        return LLMResponse(content="{}", provider_model="fake:model")


class FakeRunner:
    def run(self, command: str, cwd: Path, timeout_seconds: int = 120) -> CommandResult:
        return CommandResult(command=command, exit_code=0, stdout="ok", stderr="")


class AlwaysApproveGate:
    def prompt_gate(self, stage: Stage, artifact_path: str, state: ProjectState) -> GateDecision:
        return GateDecision(action=GateAction.APPROVE)


def test_full_pipeline_approves_to_done(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    store.save_state(ProjectState(project_name="demo", idea="cli app", target_dir=str(tmp_path)))

    agents: dict[Stage, BaseAgent] = {
        Stage.OUTLINE: FakeAgent(Stage.OUTLINE, store),
        Stage.DESIGN: FakeAgent(Stage.DESIGN, store),
        Stage.CODE: FakeAgent(Stage.CODE, store),
        Stage.TEST_GEN: FakeAgent(Stage.TEST_GEN, store),
        Stage.VERIFY: VerifierAgent(FakeLLM(), store, FakeRunner()),  # type: ignore[arg-type]
    }
    orch = Orchestrator(store=store, agents=agents, gate_handler=AlwaysApproveGate())
    final = orch.run_until_done()

    assert final.current_stage == Stage.DONE
    assert all(final.stage_status[s] == "approved" for s in agents)


def test_bounded_retry_escalates_after_max_retries(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path)
    state = ProjectState(project_name="demo", idea="cli app", target_dir=str(tmp_path), max_retries=2)
    store.save_state(state)

    coder = FakeAgent(Stage.CODE, store)

    class AlwaysCodeBugVerifier(VerifierAgent):
        def run(self, st: ProjectState) -> str:
            self.last_report = VerificationReport(
                passed=False,
                exit_code=1,
                commands_run=["pytest"],
                failures=[
                    FailureItem(
                        category=FailureCategory.CODE_BUG,
                        summary="Assertion failed",
                        affected_files=["app.py"],
                        suggested_fix="Fix return value",
                    )
                ],
            )
            return self._save_report(st, self.last_report)

    agents: dict[Stage, BaseAgent] = {
        Stage.OUTLINE: FakeAgent(Stage.OUTLINE, store),
        Stage.DESIGN: FakeAgent(Stage.DESIGN, store),
        Stage.CODE: coder,
        Stage.TEST_GEN: FakeAgent(Stage.TEST_GEN, store),
        Stage.VERIFY: AlwaysCodeBugVerifier(FakeLLM(), store, FakeRunner()),  # type: ignore[arg-type]
    }
    orch = Orchestrator(store=store, agents=agents, gate_handler=AlwaysApproveGate())
    final = orch.run_until_done()

    assert coder.revisions == 2
    assert final.retry_counts["verify_to_code"] == 2
    assert final.current_stage == Stage.DONE
