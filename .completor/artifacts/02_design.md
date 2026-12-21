# Stage 2: Technical Design & Architecture

> Status: **Ready for HIL Gate 2 Review**  
> Grounded in: [01_outline.md](file:///k:/Projects/new%20project/.completor/artifacts/01_outline.md) and [MEMORY.md](file:///k:/Projects/new%20project/MEMORY.md)

## 1. Architecture Overview
A modular **Python 3.11+ CLI application** built around a deterministic **State Machine Orchestrator**. Keeping the orchestrator as a clean, framework-free Python engine ensures simple debugging, reliable HIL pause/resume, and easy future wrapping by FastAPI or a Web UI.

```mermaid
flowchart LR
    CLI["CLI Layer (Typer + Rich)"] --> ORCH["Orchestrator State Machine"]
    ORCH --> STORE["Artifact & State Store (.completor/)"]
    ORCH --> LLM["LLM Router (Provider-Agnostic)"]
    ORCH --> RUN["SandboxRunner (Local Subprocess)"]
    ORCH --> A1["Agent 1: Outline"]
    ORCH --> A2["Agent 2: Design"]
    ORCH --> A3["Agent 3: Coder"]
    ORCH --> A4["Agent 4: Test Gen"]
    ORCH --> A5["Agent 5: Verifier"]
    A1 & A2 & A3 & A4 & A5 --> LLM
    A5 --> RUN
```

## 2. Tech Stack & Dependencies
| Concern | Library / Tool | Rationale |
| --- | --- | --- |
| CLI & Prompts | `typer`, `rich` | Clean commands, tables, markdown rendering, diff views, interactive menus |
| Data Models & Validation | `pydantic>=2.7` | Strict schemas for `state.json`, `task_plan.json`, and structured LLM outputs |
| LLM Provider Layer | `litellm` (behind internal `LLMClient` protocol) | Swap Gemini / OpenAI / Anthropic / Ollama per agent via config |
| Config & Env | `pydantic-settings`, `python-dotenv` | Typed settings from `.env` and `completor.yaml` |
| File Diffing | stdlib `difflib` | Zero-dep unified diffs for HIL Gate 3/4 code reviews |
| Subprocess Execution | stdlib `subprocess` | Timeout, cwd scoping, stdout/stderr capture for Agent 5 |
| Testing | `pytest`, `pytest-mock` | Fast unit & integration tests with mocked LLM calls |

## 3. Repository Structure
```text
completor/
  pyproject.toml
  .env.example
  completor.yaml               # Default per-agent model routing & limits
  src/
    completor/
      __init__.py
      cli.py                   # Typer commands: init, run, status, approve, revise, jump
      config.py                # Pydantic settings & model routing
      orchestrator.py          # State machine transitions, retry loops, HIL pause/resume
      models.py                # Pydantic schemas (ProjectState, TaskPlan, TestMatrix, etc.)
      store.py                 # Atomic .completor/ state & artifact persistence + history snapshots
      llm/
        client.py              # LLMClient protocol + LiteLLM implementation + token/cost tracker
      runner/
        base.py                # Abstract SandboxRunner protocol
        local.py               # LocalSubprocessRunner with confirmation prompt & timeouts
      ui/
        hil.py                 # Rich HIL gate UI (Approve / Edit / Revise / Jump Back)
      agents/
        base.py                # BaseAgent abstract class (run, revise, prompt loader)
        outline_agent.py       # Agent 1: Interactive Q&A + 01_outline.md
        design_agent.py        # Agent 2: 02_design.md + task_plan.json
        coder_agent.py         # Agent 3: Scaffolds & writes code from task_plan.json
        test_agent.py          # Agent 4: Writes tests + 04_test_matrix.md
        verifier_agent.py      # Agent 5: Runs checks, classifies failures, writes 05_verification_report.md
  tests/
    test_orchestrator.py
    test_store.py
    test_local_runner.py
    test_agents_contract.py
```

## 4. Core Data Schemas (`models.py`)

### 4.1 Workflow State (`state.json`)
```python
class Stage(str, Enum):
    INIT = "init"
    OUTLINE = "outline"
    DESIGN = "design"
    CODE = "code"
    TEST_GEN = "test_gen"
    VERIFY = "verify"
    DONE = "done"

class GateAction(str, Enum):
    APPROVE = "approve"
    EDIT = "edit"
    REVISE = "revise"
    JUMP_BACK = "jump_back"

class ProjectState(BaseModel):
    project_name: str
    target_dir: str
    current_stage: Stage = Stage.INIT
    stage_status: dict[Stage, Literal["pending", "in_progress", "approved", "stale"]]
    retry_counts: dict[str, int] = {"verify_to_code": 0, "verify_to_test": 0}
    max_retries: int = 3
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    cost_budget_usd: float = 5.0
    active_artifacts: dict[str, str]  # artifact_key -> relative path
    updated_at: datetime
```

### 4.2 Build Task Plan (`task_plan.json`)
```python
class BuildTask(BaseModel):
    id: str                      # e.g., "T1", "T2"
    title: str
    description: str
    target_files: list[str]
    dependencies: list[str]      # task IDs
    acceptance_criteria: list[str]
    status: Literal["pending", "done", "failed"] = "pending"

class TaskPlan(BaseModel):
    project_summary: str
    tech_stack: list[str]
    setup_commands: list[str]
    test_commands: list[str]
    tasks: list[BuildTask]
```

### 4.3 Verification Result (`VerificationReport`)
```python
class FailureCategory(str, Enum):
    CODE_BUG = "code_bug"
    TEST_BUG = "test_bug"
    ENV_ISSUE = "env_issue"
    DESIGN_FLAW = "design_flaw"

class FailureItem(BaseModel):
    category: FailureCategory
    summary: str
    affected_files: list[str]
    suggested_fix: str
    raw_excerpt: str

class VerificationReport(BaseModel):
    passed: bool
    exit_code: int
    commands_run: list[str]
    failures: list[FailureItem]
    summary_markdown: str
```

### 4.4 Per-Agent LLM Provider Configuration (`completor.yaml` & `config.py`)
Users can assign a **different provider, model, and endpoint** to every agent independently:

```python
class AgentLLMConfig(BaseModel):
    provider: Literal["openai", "anthropic", "gemini", "ollama", "openrouter", "custom"]
    model: str                          # e.g. "gpt-4.1", "claude-sonnet-4-20250514", "gemini-2.5-pro", "qwen2.5-coder:14b"
    api_key_env: str | None = None      # e.g. "GEMINI_API_KEY" (None for local Ollama)
    base_url: str | None = None         # Optional override for Ollama / OpenAI-compatible servers
    temperature: float = 0.2
    max_tokens: int = 8192

class CompletorConfig(BaseModel):
    default_llm: AgentLLMConfig
    agents: dict[Stage, AgentLLMConfig] # Per-agent override; falls back to default_llm
```

Example `completor.yaml`:
```yaml
default_llm:
  provider: gemini
  model: gemini-2.5-flash
  api_key_env: GEMINI_API_KEY

agents:
  outline:
    provider: gemini
    model: gemini-2.5-pro
    api_key_env: GEMINI_API_KEY
  design:
    provider: anthropic
    model: claude-sonnet-4-20250514
    api_key_env: ANTHROPIC_API_KEY
  code:
    provider: openai
    model: gpt-4.1
    api_key_env: OPENAI_API_KEY
  test_gen:
    provider: ollama
    model: qwen2.5-coder:14b
    base_url: http://localhost:11434
  verify:
    provider: gemini
    model: gemini-2.5-flash
    api_key_env: GEMINI_API_KEY
```

**LLM Router Behavior (`llm/client.py`):**
- Resolves `config.agents.get(stage, config.default_llm)` and formats the `litellm` model string (`<provider>/<model>`).
- **Preflight Key Check:** Before running any stage, validates that the required `api_key_env` is set (or local `base_url` is configured) and fails fast with a clear setup message if missing.
- **Per-Agent Cost Tracking:** Records tokens and estimated USD cost tagged by both `agent` and `provider/model` in `state.json`.
- **Interactive Selection:** `completor init` offers to pick a single default or configure each agent's provider/model interactively.

## 5. Orchestrator State Machine & Routing Rules
1. **Linear Forward Flow:** `INIT → OUTLINE → DESIGN → CODE → TEST_GEN → VERIFY → DONE`.
2. **HIL Gate Enforcement:** Orchestrator **always** persists state before entering a gate and pauses until the user chooses an action:
   - `Approve`: Mark stage `approved`, snapshot artifact to `.completor/history/`, advance.
   - `Edit`: Open artifact in `$EDITOR` (or wait for manual file edit), reload, re-show summary/confirm.
   - `Revise`: Collect free-text feedback, invoke current agent's `revise(feedback)`, increment revision snapshot.
   - `Jump Back`: Select earlier stage; mark all downstream stages `stale` (keeping files in history).
3. **Bounded Auto-Fix Loop (`VERIFY`):**
   - If `passed == True`: proceed to final sign-off (`DONE`).
   - If failure is `code_bug` and `retry_counts["verify_to_code"] < max_retries`: increment counter, route failure context to **Agent 3**, re-run **Agent 5** (with HIL diff confirmation before applying destructive changes).
   - If failure is `test_bug` and `retry_counts["verify_to_test"] < max_retries`: route to **Agent 4**, re-run **Agent 5**.
   - If `design_flaw`, `env_issue`, or retries exhausted: pause and escalate at **HIL Gate 5**.

## 6. Safety & Local Subprocess Runner (`runner/local.py`)
- Executes commands strictly inside `target_dir`.
- Before running any command, displays the exact command and working directory and prompts `[y/N]` (with an optional `--auto-approve-safe` flag only for read-only test commands like `pytest` later).
- Enforces configurable timeout (default `120s`).
- Blocks obviously destructive patterns outside target directory.
- Implements `SandboxRunner` protocol so `DockerSandboxRunner` can be dropped in later with zero orchestrator changes.

## 7. CLI Command Surface
- `completor init "<project idea>"` — Initializes `.completor/`, configures default or per-agent LLM providers, creates `state.json`, starts Stage 1.
- `completor config [--agent <stage> --provider <p> --model <m>]` — View or update per-agent LLM provider/model assignments (interactive picker when called with no flags).
- `completor run` — Resumes from `current_stage`, running agents with their configured LLM provider and pausing at HIL gates.
- `completor status` — Prints Rich table of stage statuses, assigned `provider/model` per agent, retry counts, token/cost usage, and artifacts.
- `completor approve` / `completor revise "<feedback>"` / `completor jump <stage>` — Non-interactive gate controls for scripting or manual step-through.

## 8. Ordered Implementation Plan (for Stage 3)
| Task | Module(s) | Description |
| --- | --- | --- |
| T1 | `pyproject.toml`, `config.py`, `models.py` | Package scaffold, dependencies, Pydantic schemas & config |
| T2 | `store.py` | Atomic `.completor/` state/artifact read-write & history snapshots |
| T3 | `llm/client.py` | `LLMClient` protocol, LiteLLM wrapper, token/cost tracking |
| T4 | `runner/base.py`, `runner/local.py` | `SandboxRunner` interface & local runner with confirmation prompts |
| T5 | `agents/base.py`, `outline_agent.py`, `design_agent.py` | Agents 1 & 2 (interactive Q&A + design & `task_plan.json`) |
| T6 | `agents/coder_agent.py`, `test_agent.py`, `verifier_agent.py` | Agents 3, 4 & 5 (code gen, test gen, verification & failure classification) |
| T7 | `orchestrator.py`, `ui/hil.py`, `cli.py` | State machine, HIL gate menus, Typer CLI wiring |
| T8 | `tests/` | Unit tests for store, orchestrator transitions, retry bounds, and local runner (mocked LLMs) |

## 9. Testing & Acceptance Strategy
- **Unit tests (no API keys required):** Mock `LLMClient` and `SandboxRunner` to deterministically test state transitions, `stale` invalidation on jump-back, max retry escalation, and atomic writes.
- **Confirmation safety test:** Verify `LocalSubprocessRunner` refuses execution when user denies confirmation and respects timeout.
- **Smoke test:** Run `completor init "simple CLI todo app"` end-to-end with a real LLM key once built.
