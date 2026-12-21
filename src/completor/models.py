"""Core Pydantic schemas for state, configuration, tasks, and verification."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Stage(str, Enum):
    INIT = "init"
    OUTLINE = "outline"
    DESIGN = "design"
    CODE = "code"
    TEST_GEN = "test_gen"
    VERIFY = "verify"
    SECURITY = "security"
    DOCS = "docs"
    DONE = "done"


AGENT_STAGES: list[Stage] = [
    Stage.OUTLINE,
    Stage.DESIGN,
    Stage.CODE,
    Stage.TEST_GEN,
    Stage.VERIFY,
]

EXTENSION_STAGES: list[Stage] = [
    Stage.SECURITY,
    Stage.DOCS,
]

ALL_AGENT_STAGES: list[Stage] = [*AGENT_STAGES, *EXTENSION_STAGES]


class GateAction(str, Enum):
    APPROVE = "approve"
    EDIT = "edit"
    REVISE = "revise"
    JUMP_BACK = "jump_back"


class FailureCategory(str, Enum):
    CODE_BUG = "code_bug"
    TEST_BUG = "test_bug"
    ENV_ISSUE = "env_issue"
    DESIGN_FLAW = "design_flaw"


ProviderName = Literal["openai", "anthropic", "gemini", "ollama", "openrouter", "custom"]
StageStatusValue = Literal["pending", "in_progress", "approved", "stale"]


class AgentLLMConfig(BaseModel):
    provider: ProviderName
    model: str
    api_key_env: str | None = None
    base_url: str | None = None
    temperature: float = 0.2
    max_tokens: int = 8192

    def qualified_model(self) -> str:
        """Format model identifier for LiteLLM."""
        if "/" in self.model:
            return self.model
        if self.provider == "openai":
            return self.model
        if self.provider == "custom":
            return f"openai/{self.model}"
        return f"{self.provider}/{self.model}"

    def label(self) -> str:
        return f"{self.provider}:{self.model}"


class CompletorConfig(BaseModel):
    default_llm: AgentLLMConfig
    agents: dict[Stage, AgentLLMConfig] = Field(default_factory=dict)

    def for_stage(self, stage: Stage) -> AgentLLMConfig:
        return self.agents.get(stage, self.default_llm)


class AgentUsage(BaseModel):
    provider_model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    calls: int = 0


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _default_stage_status() -> dict[Stage, StageStatusValue]:
    return {stage: "pending" for stage in AGENT_STAGES}


class ProjectState(BaseModel):
    project_name: str
    idea: str
    target_dir: str
    current_stage: Stage = Stage.OUTLINE
    stage_status: dict[Stage, StageStatusValue] = Field(default_factory=_default_stage_status)
    retry_counts: dict[str, int] = Field(
        default_factory=lambda: {"verify_to_code": 0, "verify_to_test": 0}
    )
    max_retries: int = 3
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    cost_budget_usd: float = 5.0
    usage_by_stage: dict[Stage, AgentUsage] = Field(default_factory=dict)
    active_artifacts: dict[str, str] = Field(default_factory=dict)
    qa_history: list[dict[str, str]] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=_utcnow)

    def touch(self) -> None:
        self.updated_at = _utcnow()

    def record_usage(
        self,
        stage: Stage,
        provider_model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
    ) -> None:
        usage = self.usage_by_stage.get(stage)
        if usage is None:
            usage = AgentUsage(provider_model=provider_model)
            self.usage_by_stage[stage] = usage
        else:
            usage.provider_model = provider_model
        usage.prompt_tokens += prompt_tokens
        usage.completion_tokens += completion_tokens
        usage.cost_usd += cost_usd
        usage.calls += 1
        self.total_tokens += prompt_tokens + completion_tokens
        self.total_cost_usd += cost_usd
        self.touch()


class BuildTask(BaseModel):
    id: str
    title: str
    description: str
    target_files: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    status: Literal["pending", "done", "failed"] = "pending"


class TaskPlan(BaseModel):
    project_summary: str
    tech_stack: list[str] = Field(default_factory=list)
    setup_commands: list[str] = Field(default_factory=list)
    test_commands: list[str] = Field(default_factory=list)
    tasks: list[BuildTask] = Field(default_factory=list)


class GeneratedFile(BaseModel):
    path: str
    content: str


class CodeBundle(BaseModel):
    summary: str
    files: list[GeneratedFile] = Field(default_factory=list)
    notes: str = ""


class FailureItem(BaseModel):
    category: FailureCategory
    summary: str
    affected_files: list[str] = Field(default_factory=list)
    suggested_fix: str = ""
    raw_excerpt: str = ""


class VerificationReport(BaseModel):
    passed: bool
    exit_code: int = 0
    commands_run: list[str] = Field(default_factory=list)
    failures: list[FailureItem] = Field(default_factory=list)
    summary_markdown: str = ""
