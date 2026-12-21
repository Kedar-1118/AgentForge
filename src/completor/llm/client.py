"""Provider-agnostic LLM router with per-agent model selection and preflight checks."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from completor.models import AgentLLMConfig, CompletorConfig, ProjectState, Stage

T = TypeVar("T", bound=BaseModel)


class MissingAPIKeyError(RuntimeError):
    """Raised before calling an LLM when the agent's configured API key is missing."""


@dataclass
class LLMResponse:
    content: str
    provider_model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0


class LLMClient(Protocol):
    """Minimal protocol so agents stay testable with deterministic fakes."""

    def validate_stage(self, stage: Stage) -> AgentLLMConfig: ...

    def complete(
        self,
        stage: Stage,
        system_prompt: str,
        user_prompt: str,
        state: ProjectState | None = None,
        json_mode: bool = False,
    ) -> LLMResponse: ...


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract a JSON object from raw text or a fenced ```json code block."""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    candidate = fenced.group(1) if fenced else text.strip()
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("LLM response did not contain a valid JSON object.")
    return json.loads(candidate[start : end + 1])


def complete_structured(
    client: LLMClient,
    stage: Stage,
    system_prompt: str,
    user_prompt: str,
    schema: type[T],
    state: ProjectState | None = None,
) -> T:
    """Request JSON from the LLM and validate it against a Pydantic schema."""
    schema_hint = json.dumps(schema.model_json_schema(), indent=2)
    augmented_system = (
        f"{system_prompt}\n\n"
        "Respond ONLY with a single valid JSON object matching this schema:\n"
        f"```json\n{schema_hint}\n```"
    )
    response = client.complete(
        stage=stage,
        system_prompt=augmented_system,
        user_prompt=user_prompt,
        state=state,
        json_mode=True,
    )
    payload = extract_json_object(response.content)
    return schema.model_validate(payload)


class LiteLLMClient:
    """Routes each stage to its configured provider/model via LiteLLM."""

    def __init__(self, config: CompletorConfig) -> None:
        self.config = config

    def validate_stage(self, stage: Stage) -> AgentLLMConfig:
        cfg = self.config.for_stage(stage)
        if cfg.api_key_env and not os.getenv(cfg.api_key_env):
            raise MissingAPIKeyError(
                f"Agent '{stage.value}' is configured for {cfg.label()}, "
                f"but environment variable '{cfg.api_key_env}' is not set. "
                "Add it to your .env file or switch providers with `completor config`."
            )
        return cfg

    def complete(
        self,
        stage: Stage,
        system_prompt: str,
        user_prompt: str,
        state: ProjectState | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        cfg = self.validate_stage(stage)
        import litellm  # imported lazily so unit tests run without litellm overhead

        kwargs: dict[str, Any] = {
            "model": cfg.qualified_model(),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": cfg.temperature,
            "max_tokens": cfg.max_tokens,
        }
        if cfg.api_key_env:
            kwargs["api_key"] = os.getenv(cfg.api_key_env)
        if cfg.base_url:
            kwargs["base_url"] = cfg.base_url
        if json_mode and cfg.provider in {"openai", "gemini", "openrouter"}:
            kwargs["response_format"] = {"type": "json_object"}

        raw = litellm.completion(**kwargs)
        content = raw.choices[0].message.content or ""
        usage = getattr(raw, "usage", None)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)

        try:
            cost = float(litellm.completion_cost(completion_response=raw) or 0.0)
        except Exception:
            cost = 0.0

        if state is not None:
            state.record_usage(
                stage=stage,
                provider_model=cfg.label(),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_usd=cost,
            )

        return LLMResponse(
            content=content,
            provider_model=cfg.label(),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=cost,
        )
