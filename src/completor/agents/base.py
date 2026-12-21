"""Base helper shared by all stage agents."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from completor.llm.client import LLMClient
from completor.models import ProjectState, Stage
from completor.store import ArtifactStore


def safe_write_repo_file(target_dir: Path, rel_path: str, content: str) -> Path:
    """Write a generated file strictly inside target_dir."""
    root = target_dir.resolve()
    dest = (root / rel_path).resolve()
    try:
        dest.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Refusing to write outside target_dir: {rel_path}") from exc
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")
    return dest


class BaseAgent(ABC):
    stage: Stage

    def __init__(self, llm: LLMClient, store: ArtifactStore) -> None:
        self.llm = llm
        self.store = store

    @abstractmethod
    def run(self, state: ProjectState) -> str:
        """Execute this agent's primary task and return path to its main artifact."""

    @abstractmethod
    def revise(self, state: ProjectState, feedback: str) -> str:
        """Regenerate this agent's artifact incorporating human feedback."""
