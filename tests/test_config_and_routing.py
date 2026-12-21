"""Tests for per-agent LLM provider/model routing and preflight key validation."""

from pathlib import Path

import pytest

from completor.config import load_config, save_config, set_agent_llm
from completor.llm.client import LiteLLMClient, MissingAPIKeyError
from completor.models import AgentLLMConfig, CompletorConfig, Stage


def test_per_agent_routing_and_yaml_roundtrip(tmp_path: Path) -> None:
    cfg = CompletorConfig(
        default_llm=AgentLLMConfig(provider="gemini", model="gemini-2.5-flash", api_key_env="GEMINI_API_KEY")
    )
    cfg = set_agent_llm(cfg, Stage.DESIGN, "anthropic", "claude-sonnet-4-20250514")
    cfg = set_agent_llm(cfg, Stage.CODE, "openai", "gpt-4.1")
    cfg = set_agent_llm(cfg, Stage.TEST_GEN, "ollama", "qwen2.5-coder:14b")

    path = save_config(cfg, base_dir=tmp_path)
    loaded = load_config(config_path=path, base_dir=tmp_path)

    assert loaded.for_stage(Stage.OUTLINE).label() == "gemini:gemini-2.5-flash"
    assert loaded.for_stage(Stage.DESIGN).qualified_model() == "anthropic/claude-sonnet-4-20250514"
    assert loaded.for_stage(Stage.CODE).qualified_model() == "gpt-4.1"
    assert loaded.for_stage(Stage.TEST_GEN).base_url == "http://localhost:11434"
    assert loaded.for_stage(Stage.TEST_GEN).api_key_env is None


def test_preflight_missing_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cfg = CompletorConfig(
        default_llm=AgentLLMConfig(provider="gemini", model="gemini-2.5-flash", api_key_env="GEMINI_API_KEY"),
        agents={
            Stage.DESIGN: AgentLLMConfig(
                provider="anthropic",
                model="claude-sonnet-4-20250514",
                api_key_env="ANTHROPIC_API_KEY",
            )
        },
    )
    client = LiteLLMClient(cfg)
    with pytest.raises(MissingAPIKeyError, match="ANTHROPIC_API_KEY"):
        client.validate_stage(Stage.DESIGN)


def test_ollama_requires_no_api_key() -> None:
    cfg = CompletorConfig(
        default_llm=AgentLLMConfig(provider="ollama", model="qwen2.5-coder:14b", base_url="http://localhost:11434")
    )
    client = LiteLLMClient(cfg)
    resolved = client.validate_stage(Stage.TEST_GEN)
    assert resolved.provider == "ollama"
