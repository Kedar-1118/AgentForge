"""Agent 1 — Discovery & Outline Agent (interactive Q&A + 01_outline.md)."""

from __future__ import annotations

from collections.abc import Callable

from completor.agents.base import BaseAgent
from completor.llm.client import LLMClient, complete_structured
from completor.models import ProjectState, Stage
from completor.store import ArtifactStore
from pydantic import BaseModel, Field

ARTIFACT_NAME = "01_outline.md"

QUESTIONS_SYSTEM = (
    "You are Agent 1 (Product Discovery Analyst). Given a user's project idea, "
    "produce 3 to 5 concise, high-leverage clarifying questions to nail down scope, "
    "target users, preferred stack/constraints, MVP boundaries, and acceptance criteria."
)

OUTLINE_SYSTEM = (
    "You are Agent 1 (Product Discovery Analyst). Produce a clear, structured Markdown "
    "project outline containing: Vision & Problem Statement, Target Users, MVP Scope, "
    "Out of Scope, Functional Requirements, Non-Functional Requirements, Constraints, "
    "Milestones, and measurable Acceptance Criteria (numbered AC-1, AC-2, ...)."
)


class ClarifyingQuestions(BaseModel):
    questions: list[str] = Field(default_factory=list)


class OutlineAgent(BaseAgent):
    stage = Stage.OUTLINE

    def __init__(
        self,
        llm: LLMClient,
        store: ArtifactStore,
        ask_fn: Callable[[str], str] | None = None,
    ) -> None:
        super().__init__(llm, store)
        self.ask_fn = ask_fn

    def generate_questions(self, state: ProjectState) -> list[str]:
        result = complete_structured(
            client=self.llm,
            stage=self.stage,
            system_prompt=QUESTIONS_SYSTEM,
            user_prompt=f"Project name: {state.project_name}\nIdea: {state.idea}",
            schema=ClarifyingQuestions,
            state=state,
        )
        return result.questions[:5]

    def _collect_qa(self, state: ProjectState) -> None:
        if state.qa_history or self.ask_fn is None:
            return
        questions = self.generate_questions(state)
        for q in questions:
            answer = self.ask_fn(q)
            state.qa_history.append({"question": q, "answer": answer})
        self.store.save_state(state)

    def _format_qa(self, state: ProjectState) -> str:
        if not state.qa_history:
            return "(No additional Q&A provided.)"
        return "\n".join(
            f"- **Q:** {item['question']}\n  **A:** {item['answer']}"
            for item in state.qa_history
        )

    def run(self, state: ProjectState) -> str:
        self._collect_qa(state)
        user_prompt = (
            f"Project name: {state.project_name}\n"
            f"Original idea: {state.idea}\n\n"
            f"Clarifying Q&A:\n{self._format_qa(state)}"
        )
        resp = self.llm.complete(self.stage, OUTLINE_SYSTEM, user_prompt, state=state)
        path = self.store.save_artifact(ARTIFACT_NAME, resp.content, state=state)
        return str(path)

    def revise(self, state: ProjectState, feedback: str) -> str:
        current = self.store.read_artifact(ARTIFACT_NAME)
        self.store.snapshot_artifact(ARTIFACT_NAME, label="before_revise")
        user_prompt = (
            f"Current outline:\n{current}\n\n"
            f"Human feedback to incorporate:\n{feedback}\n\n"
            "Return the complete updated Markdown outline."
        )
        resp = self.llm.complete(self.stage, OUTLINE_SYSTEM, user_prompt, state=state)
        path = self.store.save_artifact(ARTIFACT_NAME, resp.content, state=state)
        return str(path)
