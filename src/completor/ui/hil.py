"""Rich-powered Human-in-the-Loop gate menus and status rendering."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from completor.models import AGENT_STAGES, CompletorConfig, GateAction, ProjectState, Stage
from completor.orchestrator import GateDecision


class RichGateHandler:
    """Displays generated artifact previews and collects HIL gate decisions."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console()

    def prompt_gate(self, stage: Stage, artifact_path: str, state: ProjectState) -> GateDecision:
        path = Path(artifact_path)
        preview = path.read_text(encoding="utf-8")[:2500] if path.exists() else "(artifact missing)"
        self.console.print(
            Panel(
                Markdown(preview) if path.suffix == ".md" else preview,
                title=f"HIL Gate — {stage.value.upper()} ({path.name})",
                border_style="cyan",
            )
        )
        choice = Prompt.ask(
            "Choose action",
            choices=["approve", "edit", "revise", "jump"],
            default="approve",
        )
        if choice == "approve":
            return GateDecision(action=GateAction.APPROVE)
        if choice == "edit":
            editor = os.getenv("EDITOR")
            if editor and path.exists():
                subprocess.run([editor, str(path)], check=False)
            else:
                self.console.print(f"[yellow]Edit `{path}` manually, then press Enter.[/yellow]")
                input()
            return GateDecision(action=GateAction.EDIT)
        if choice == "revise":
            feedback = Prompt.ask("Enter revision feedback")
            return GateDecision(action=GateAction.REVISE, feedback=feedback)

        valid_targets = [s.value for s in AGENT_STAGES]
        target = Prompt.ask("Jump back to stage", choices=valid_targets, default=Stage.OUTLINE.value)
        return GateDecision(action=GateAction.JUMP_BACK, jump_to=Stage(target))


def render_status_table(
    state: ProjectState,
    config: CompletorConfig,
    console: Console | None = None,
) -> None:
    con = console or Console()
    table = Table(title=f"Completor Status — {state.project_name} (current: {state.current_stage.value})")
    table.add_column("Stage", style="cyan")
    table.add_column("Status")
    table.add_column("Assigned LLM", style="magenta")
    table.add_column("Tokens", justify="right")
    table.add_column("Cost (USD)", justify="right")

    for stage in AGENT_STAGES:
        llm_cfg = config.for_stage(stage)
        usage = state.usage_by_stage.get(stage)
        tokens = str(usage.prompt_tokens + usage.completion_tokens) if usage else "0"
        cost = f"${usage.cost_usd:.4f}" if usage else "$0.0000"
        status = state.stage_status.get(stage, "pending")
        table.add_row(stage.value, status, llm_cfg.label(), tokens, cost)

    con.print(table)
    con.print(
        f"Retries: code={state.retry_counts.get('verify_to_code', 0)}/{state.max_retries}, "
        f"test={state.retry_counts.get('verify_to_test', 0)}/{state.max_retries} | "
        f"Total Cost: ${state.total_cost_usd:.4f} / ${state.cost_budget_usd:.2f}"
    )
