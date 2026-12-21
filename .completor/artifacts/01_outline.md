# Multi-Agent Project Completor Tool — Outline (Approved Stage 1)

## 1. Vision & Core Concept
A **Human-in-the-Loop (HIL) Multi-Agent Project Completor** that takes a raw project idea from a user and drives it from discovery through design, implementation, test generation, and verified execution—with explicit human checkpoints at every stage.

## 2. Core Agents
- **Agent 1 — Discovery & Outline Agent:** Interactive Q&A loop to clarify scope, users, tech constraints, MVP vs. later, and acceptance criteria -> `01_outline.md`.
- **Agent 2 — Architecture & Design Agent:** Translates outline into architecture, folder structure, data models, API contracts, and ordered tasks -> `02_design.md`, `task_plan.json`.
- **Agent 3 — Code Implementation Agent:** Scaffolds project and writes modular code following `task_plan.json` -> source files + `03_build_log.md`.
- **Agent 4 — Test Case Generator Agent:** Generates unit, integration, and edge-case tests mapped to acceptance criteria -> test files + `04_test_matrix.md`.
- **Agent 5 — Verification & Runner Agent:** Runs build, lint, type-check, and tests; classifies failures (`code_bug`, `test_bug`, `env_issue`, `design_flaw`); runs bounded retry loop (max 3) -> `05_verification_report.md`.
- **Optional Extension Agents:** Security/Code Review, Documentation/DevOps, Deployment.

## 3. HIL Gates & Guardrails
- Standard actions at every gate: **Approve / Edit Inline / Request Revision / Jump Back**.
- Max 3 auto-retry loops (`Agent 5 -> Agent 3`) before escalating to human.
- Explicit confirmation before installing packages or executing shell commands.
- Cost/token tracking per stage.

## 4. MVP Decisions (Locked)
- **Stack:** Python 3.11+ (custom state machine orchestrator; FastAPI / LangGraph optional later).
- **Interface:** CLI first (Web UI later).
- **Execution:** Local subprocess with confirmation prompts (Docker later).
