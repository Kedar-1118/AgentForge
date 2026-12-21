"""Load, validate, and persist per-agent LLM configuration (completor.yaml)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from completor.models import AgentLLMConfig, CompletorConfig, ProviderName, Stage

DEFAULT_CONFIG_FILENAME = "completor.yaml"

DEFAULT_API_KEY_ENV: dict[str, str | None] = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "ollama": None,
    "custom": "CUSTOM_API_KEY",
}


def default_config() -> CompletorConfig:
    """Fallback configuration when no completor.yaml exists."""
    return CompletorConfig(
        default_llm=AgentLLMConfig(
            provider="gemini",
            model="gemini-2.5-flash",
            api_key_env="GEMINI_API_KEY",
        ),
        agents={},
    )


def load_config(config_path: Path | None = None, base_dir: Path | None = None) -> CompletorConfig:
    """Load .env and completor.yaml from the given path or workspace root."""
    root = base_dir or Path.cwd()
    env_file = root / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=False)

    path = config_path or (root / DEFAULT_CONFIG_FILENAME)
    if not path.exists():
        return default_config()

    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return CompletorConfig.model_validate(raw)


def save_config(config: CompletorConfig, config_path: Path | None = None, base_dir: Path | None = None) -> Path:
    """Serialize CompletorConfig cleanly to YAML."""
    root = base_dir or Path.cwd()
    path = config_path or (root / DEFAULT_CONFIG_FILENAME)
    payload: dict[str, Any] = {
        "default_llm": config.default_llm.model_dump(exclude_none=True),
        "agents": {
            stage.value: cfg.model_dump(exclude_none=True)
            for stage, cfg in config.agents.items()
        },
    }
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path


def set_agent_llm(
    config: CompletorConfig,
    stage: Stage,
    provider: ProviderName,
    model: str,
    api_key_env: str | None = None,
    base_url: str | None = None,
    temperature: float | None = None,
) -> CompletorConfig:
    """Return an updated CompletorConfig with the specified agent overridden."""
    existing = config.for_stage(stage)
    resolved_key_env = (
        api_key_env if api_key_env is not None else DEFAULT_API_KEY_ENV.get(provider)
    )
    resolved_base_url = base_url
    if provider == "ollama" and not resolved_base_url:
        resolved_base_url = "http://localhost:11434"

    updated = AgentLLMConfig(
        provider=provider,
        model=model,
        api_key_env=resolved_key_env,
        base_url=resolved_base_url,
        temperature=temperature if temperature is not None else existing.temperature,
        max_tokens=existing.max_tokens,
    )
    new_agents = dict(config.agents)
    new_agents[stage] = updated
    return config.model_copy(update={"agents": new_agents})
