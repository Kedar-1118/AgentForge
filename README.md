# Multi-Agent Project Completor

A **Human-in-the-Loop (HIL) Multi-Agent Project Completor** tool that takes a project idea and drives it through specialized AI agents—from discovery and design to code, tests, verified execution, security review, and docs—while keeping you in control at every gate.

## Agents & Pipeline
Each agent lives in its own isolated package under `src/completor/agents/<name>/` with separate `agent.py`, `prompts.py`, and `__init__.py` files for easy maintenance:

1. **Agent 1 (`outline/`):** Interactive clarifying Q&A → `01_outline.md`
2. **Agent 2 (`design/`):** System architecture & ordered task plan → `02_design.md`, `task_plan.json`
3. **Agent 3 (`coder/`):** Scaffolds & writes project code → repo files + `03_build_log.md`
4. **Agent 4 (`tester/`):** Generates automated tests & traceability matrix → test files + `04_test_matrix.md`
5. **Agent 5 (`verifier/`):** Runs build/lint/tests (local or Docker), classifies failures (`code_bug`, `test_bug`, `env_issue`, `design_flaw`), and triggers bounded auto-fix loops (max 3 retries) → `05_verification_report.md`
6. **Agent 6 (`security/` — optional):** Security & code review → `06_security_report.md`
7. **Agent 7 (`docs/` — optional):** README, Dockerfile, and CI scaffolding → `07_docs_log.md`

## Per-Agent LLM Provider Selection
Assign a **different provider and model** to any agent in `completor.yaml`, during `completor init --configure-llms`, via `completor config`, or live in the Web UI:
- Supported providers: `gemini`, `openai`, `anthropic`, `ollama`, `openrouter`, `custom` (any OpenAI-compatible `base_url`)
- Includes preflight API key validation before each stage runs and per-agent token/cost tracking.

## Installation
```powershell
pip install -e ".[dev]"        # Core CLI + tests
pip install -e ".[web,dev]"    # Adds FastAPI + Uvicorn Web UI
copy .env.example .env         # Fill in keys for the providers you use
```

## Usage
```powershell
completor init "Build a CLI todo app" --name todo-cli --configure-llms
completor config
completor config --agent code --provider anthropic --model claude-sonnet-4-20250514
completor run --runner local   # or --runner docker
completor status
completor extend security      # Agent 6: security review
completor extend docs          # Agent 7: docs & DevOps
completor serve --port 8000    # Launch Web UI
```

## Testing
```powershell
pytest -v
```
