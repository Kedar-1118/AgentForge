"""Typer CLI entrypoint for the Multi-Agent Project Completor."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.prompt import Confirm, Prompt

from completor.agents import (
    CoderAgent,
    DesignAgent,
    DocsAgent,
    OutlineAgent,
    SecurityAgent,
    TestAgent,
    VerifierAgent,
)
from completor.config import DEFAULT_API_KEY_ENV, load_config, save_config, set_agent_llm
from completor.llm import LiteLLMClient
from completor.models import (
    AGENT_STAGES,
    ALL_AGENT_STAGES,
    ProjectState,
    ProviderName,
    Stage,
)
from completor.orchestrator import Orchestrator
from completor.runner import DockerSandboxRunner, LocalSubprocessRunner
from completor.store import ArtifactStore
from completor.ui import RichGateHandler, render_status_table

app = typer.Typer(help="Human-in-the-Loop Multi-Agent Project Completor CLI")
console = Console()

PROVIDERS = ["gemini", "openai", "anthropic", "ollama", "openrouter", "custom"]


def _build_orchestrator(root: Path, runner_kind: str = "local") -> tuple[Orchestrator, ArtifactStore]:
    cfg = load_config(base_dir=root)
    store = ArtifactStore(root)
    llm = LiteLLMClient(cfg)
    runner = (
        DockerSandboxRunner(allowed_root=root)
        if runner_kind == "docker"
        else LocalSubprocessRunner(allowed_root=root)
    )

    agents = {
        Stage.OUTLINE: OutlineAgent(llm, store, ask_fn=lambda q: Prompt.ask(f"[bold cyan]{q}[/bold cyan]")),
        Stage.DESIGN: DesignAgent(llm, store),
        Stage.CODE: CoderAgent(llm, store),
        Stage.TEST_GEN: TestAgent(llm, store),
        Stage.VERIFY: VerifierAgent(llm, store, runner=runner),
    }
    return Orchestrator(store=store, agents=agents, gate_handler=RichGateHandler(console)), store


@app.command()
def init(
    idea: str = typer.Argument(..., help="Your project idea"),
    name: str = typer.Option("my-project", "--name", "-n", help="Project name"),
    target_dir: Path = typer.Option(Path("."), "--dir", "-d", help="Project workspace directory"),
    configure_llms: bool = typer.Option(
        False, "--configure-llms", help="Interactively choose a provider/model per agent"
    ),
) -> None:
    """Initialize .completor/ state and optionally pick per-agent LLM providers."""
    root = target_dir.resolve()
    store = ArtifactStore(root)
    state = ProjectState(project_name=name, idea=idea, target_dir=str(root))
    store.save_state(state)

    cfg = load_config(base_dir=root)
    if configure_llms or Confirm.ask("Configure a different LLM provider/model per agent now?", default=False):
        for stage in AGENT_STAGES:
            current = cfg.for_stage(stage)
            provider = Prompt.ask(
                f"Provider for [cyan]{stage.value}[/cyan]",
                choices=PROVIDERS,
                default=current.provider,
            )
            model = Prompt.ask(f"Model for [cyan]{stage.value}[/cyan]", default=current.model)
            base_url = None
            if provider in {"ollama", "custom"}:
                base_url = Prompt.ask("Base URL", default=current.base_url or "http://localhost:11434")
            cfg = set_agent_llm(cfg, stage, provider, model, base_url=base_url)  # type: ignore[arg-type]
        save_config(cfg, base_dir=root)

    console.print(f"[green]Initialized '{name}' in {root}. Run `completor run` to start Stage 1.[/green]")


@app.command()
def config(
    agent: Optional[str] = typer.Option(None, "--agent", "-a", help="Agent stage (outline, design, code, test_gen, verify)"),
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help="LLM provider name"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Model ID"),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="Custom endpoint (e.g., Ollama URL)"),
    api_key_env: Optional[str] = typer.Option(None, "--api-key-env", help="Env var holding the API key"),
    target_dir: Path = typer.Option(Path("."), "--dir", "-d"),
) -> None:
    """View or update per-agent LLM provider/model assignments in completor.yaml."""
    root = target_dir.resolve()
    cfg = load_config(base_dir=root)

    if agent and provider and model:
        stage = Stage(agent)
        if stage not in ALL_AGENT_STAGES:
            raise typer.BadParameter(f"Stage must be one of: {[s.value for s in ALL_AGENT_STAGES]}")
        prov: ProviderName = provider  # type: ignore[assignment]
        cfg = set_agent_llm(cfg, stage, prov, model, api_key_env=api_key_env, base_url=base_url)
        path = save_config(cfg, base_dir=root)
        console.print(f"[green]Updated {stage.value} -> {prov}:{model} in {path}[/green]")
        return

    console.print("[bold]Current per-agent LLM routing:[/bold]")
    for stage in ALL_AGENT_STAGES:
        c = cfg.for_stage(stage)
        key_hint = c.api_key_env or DEFAULT_API_KEY_ENV.get(c.provider) or "none (local)"
        console.print(f"  - [cyan]{stage.value:10}[/cyan] {c.label():32} key_env={key_hint}")


@app.command()
def run(
    target_dir: Path = typer.Option(Path("."), "--dir", "-d"),
    runner: str = typer.Option("local", "--runner", "-r", help="Verification runner: local or docker"),
) -> None:
    """Run or resume the multi-agent pipeline with HIL approval gates."""
    orch, _ = _build_orchestrator(target_dir.resolve(), runner_kind=runner)
    final_state = orch.run_until_done()
    console.print(f"[bold green]Project '{final_state.project_name}' completed![/bold green]")


@app.command()
def extend(
    agent: str = typer.Argument(..., help="Extension agent to run: security or docs"),
    target_dir: Path = typer.Option(Path("."), "--dir", "-d"),
) -> None:
    """Run an optional extension agent (Agent 6: security, Agent 7: docs)."""
    root = target_dir.resolve()
    store = ArtifactStore(root)
    state = store.load_state()
    llm = LiteLLMClient(load_config(base_dir=root))

    if agent == Stage.SECURITY.value:
        out = SecurityAgent(llm, store).run(state)
    elif agent == Stage.DOCS.value:
        out = DocsAgent(llm, store).run(state)
    else:
        raise typer.BadParameter("Extension agent must be 'security' or 'docs'.")

    console.print(f"[green]Extension '{agent}' completed. Output: {out}[/green]")


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind address"),
    port: int = typer.Option(8000, "--port", "-p", help="Port to serve Web UI on"),
    target_dir: Path = typer.Option(Path("."), "--dir", "-d"),
) -> None:
    """Launch the FastAPI Web UI for inspecting artifacts, HIL gates, and LLM routing."""
    try:
        import uvicorn

        from completor.web import create_app
    except ImportError as exc:
        console.print(
            "[red]Web UI dependencies missing. Install with: pip install -e \".[web]\"[/red]"
        )
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Starting Web UI at http://{host}:{port} for {target_dir.resolve()}[/green]")
    uvicorn.run(create_app(target_dir.resolve()), host=host, port=port)


@app.command()
def status(target_dir: Path = typer.Option(Path("."), "--dir", "-d")) -> None:
    """Show stage statuses, assigned LLM providers, retry counts, and costs."""
    root = target_dir.resolve()
    store = ArtifactStore(root)
    state = store.load_state()
    cfg = load_config(base_dir=root)
    render_status_table(state, cfg, console)


@app.command()
def jump(
    stage: str = typer.Argument(..., help="Stage to jump back to"),
    target_dir: Path = typer.Option(Path("."), "--dir", "-d"),
) -> None:
    """Jump back to an earlier stage and mark downstream stages stale."""
    target_stage = Stage(stage)
    store = ArtifactStore(target_dir.resolve())
    state = store.load_state()
    store.mark_downstream_stale(state, target_stage)
    console.print(f"[yellow]Moved to '{target_stage.value}'. Downstream stages marked stale.[/yellow]")


@app.command()
def approve(target_dir: Path = typer.Option(Path("."), "--dir", "-d")) -> None:
    """Mark the current stage approved and advance to the next stage."""
    store = ArtifactStore(target_dir.resolve())
    state = store.load_state()
    cur = state.current_stage
    if cur not in AGENT_STAGES:
        console.print(f"Nothing to approve at stage '{cur.value}'.")
        return
    state.stage_status[cur] = "approved"
    idx = AGENT_STAGES.index(cur)
    state.current_stage = AGENT_STAGES[idx + 1] if idx + 1 < len(AGENT_STAGES) else Stage.DONE
    store.save_state(state)
    console.print(f"[green]Approved '{cur.value}'. Next stage: '{state.current_stage.value}'.[/green]")


@app.command()
def revise(
    feedback: str = typer.Argument(..., help="Feedback for the current agent"),
    target_dir: Path = typer.Option(Path("."), "--dir", "-d"),
) -> None:
    """Ask the current stage's agent to revise its artifact using feedback."""
    orch, store = _build_orchestrator(target_dir.resolve())
    state = store.load_state()
    agent = orch.agents[state.current_stage]
    out = agent.revise(state, feedback)
    console.print(f"[green]Revised artifact saved to {out}[/green]")


if __name__ == "__main__":
    app()
