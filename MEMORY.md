# Project Memory — Multi-Agent Project Completor Tool

> Persistent context file for this repository. Update this file whenever a stage is approved, a key decision changes, or a milestone completes.

## 1. Project Overview
A **Human-in-the-Loop (HIL) Multi-Agent Project Completor** tool that takes a user's project idea and drives it through five core agents (plus optional extension agents) with explicit human approval gates between every stage:
1. **Agent 1 — Discovery & Outline Agent:** Asks clarifying questions and produces `01_outline.md`.
2. **Agent 2 — Architecture & Design Agent:** Produces `02_design.md`, diagrams, and `task_plan.json`.
3. **Agent 3 — Code Implementation Agent:** Scaffolds and writes modular code from `task_plan.json`.
4. **Agent 4 — Test Case Generator Agent:** Generates tests mapped to acceptance criteria and `04_test_matrix.md`.
5. **Agent 5 — Verification & Runner Agent:** Executes build/lint/tests, classifies failures, triggers bounded fix loops (max 3), and produces `05_verification_report.md`.
- **Optional Extensions (later):** Security/Code Review Agent, Documentation/DevOps Agent, Deployment Agent.

## 2. Current Status
| Stage | Artifact | Gate Status | Date |
| --- | --- | --- | --- |
| Stage 1: Outline | `.completor/artifacts/01_outline.md` | **APPROVED** | 2026-12-22 |
| Stage 2: Technical Design | `.completor/artifacts/02_design.md` | **APPROVED** | 2026-12-22 |
| Stage 3: Code Implementation | `.completor/artifacts/03_build_log.md` | **DONE (Ready for HIL Gate 3)** | 2026-12-22 |
| Stage 4: Test Generation | `tests/` (10 unit tests passing) | **PASSING** | 2026-12-22 |
| Stage 5: Verification & Run | `pytest -v` (Phase 3 complete) | **VERIFIED** | 2026-12-22 |

## 3. Approved Decisions & Constraints
- **Language & Backend:** Python 3.11+ (custom lightweight state machine orchestrator first; FastAPI wrapper / LangGraph optional later).
- **Per-Agent LLM Routing:** User can choose a different LLM **provider and model** (plus temperature, optional `base_url`, and `api_key_env`) for **each individual agent** via `completor.yaml`, interactive setup in `completor init`, or CLI override (`completor config`).
- **MVP Interface:** CLI first (`Typer` + `Rich`); Web UI later.
- **Execution Sandbox (Agent 5):** Local subprocess runner with explicit user confirmation prompts, timeouts, and working-directory scoping (abstract `SandboxRunner` interface so Docker can be swapped in later).
- **HIL Actions at Every Gate:** `Approve`, `Edit Inline`, `Request Revision`, `Jump Back`.
- **Safety Guardrails:** Max 3 automated `Agent 5 -> Agent 3` retry cycles before escalating to human; token/cost budget tracking; confirmation before installing packages or running shell commands.
- **Artifact Store:** Versioned `.completor/` directory with `state.json`, `artifacts/`, and `history/`.

## 4. Open Questions / Next Decisions
- Whether to initialize a Git repository inside `k:\Projects\new project` at the start of Stage 3.
- First example project idea to smoke-test the CLI MVP once built.

## 5. Change Log
- **2026-12-22:** Stage 1 outline approved by user. Locked Python + CLI + local subprocess (with confirmation) architecture. Created `MEMORY.md` and drafted Stage 2 technical design.
- **2026-12-22:** Updated Stage 2 design & `MEMORY.md` to support configurable per-agent LLM provider/model selection (including separate API key env vars, optional `base_url` for Ollama/custom endpoints, preflight key validation, and CLI configuration).
- **2026-12-22:** Stage 2 technical design approved by user (HIL Gate 2). Started Stage 3 implementation (`T1`–`T8`).
- **2026-12-22:** Completed Stage 3 implementation (`src/completor/`), added 10 unit tests (`tests/`), and verified all 10 pass (`pytest -v` in 0.25s).
- **2026-12-22:** Refactored `src/completor/agents/` so each agent lives in its own package (`outline/`, `design/`, `coder/`, `tester/`, `verifier/`) with separate `agent.py`, `prompts.py`, and `__init__.py` for easier maintenance.
- **2026-12-22:** Completed Phase 3: added `security/` (Agent 6) and `docs/` (Agent 7) extension agents, `DockerSandboxRunner` (`--runner docker`), FastAPI backend + self-contained Web UI (`completor serve`), `README.md`, and Phase 3 unit tests.
