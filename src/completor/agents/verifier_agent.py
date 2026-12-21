"""Agent 5 — Verification & Runner Agent (runs checks, classifies failures)."""

from __future__ import annotations

import json
from pathlib import Path

from completor.agents.base import BaseAgent
from completor.llm.client import LLMClient, complete_structured
from completor.models import (
    ProjectState,
    Stage,
    TaskPlan,
    VerificationReport,
)
from completor.runner.base import CommandResult, SandboxRunner
from completor.store import ArtifactStore

REPORT_ARTIFACT = "05_verification_report.md"

CLASSIFY_SYSTEM = (
    "You are Agent 5 (Verification & QA Runner). Analyze the executed command outputs "
    "and classify every failure into one of: 'code_bug', 'test_bug', 'env_issue', or "
    "'design_flaw'. Provide concise root causes, affected files, and actionable suggested_fix."
)


class VerifierAgent(BaseAgent):
    stage = Stage.VERIFY

    def __init__(self, llm: LLMClient, store: ArtifactStore, runner: SandboxRunner) -> None:
        super().__init__(llm, store)
        self.runner = runner
        self.last_report: VerificationReport | None = None

    def _load_commands(self) -> list[str]:
        raw = self.store.read_artifact("task_plan.json")
        if not raw:
            return ["pytest"]
        plan = TaskPlan.model_validate(json.loads(raw))
        cmds = [*plan.setup_commands, *plan.test_commands]
        return cmds or ["pytest"]

    def _format_results(self, results: list[CommandResult]) -> str:
        sections: list[str] = []
        for r in results:
            status = "SKIPPED" if r.skipped else ("TIMEOUT" if r.timed_out else f"EXIT {r.exit_code}")
            sections.append(
                f"### `{r.command}` — {status}\n"
                f"STDOUT:\n```\n{r.stdout[-3000:]}\n```\n"
                f"STDERR:\n```\n{r.stderr[-3000:]}\n```"
            )
        return "\n\n".join(sections)

    def _save_report(self, state: ProjectState, report: VerificationReport) -> str:
        self.last_report = report
        status = "PASS" if report.passed else "FAIL"
        lines = [
            f"# Verification Report (Agent 5) — {status}",
            "",
            f"- **Exit Code:** `{report.exit_code}`",
            f"- **Commands Run:** {', '.join(f'`{c}`' for c in report.commands_run)}",
            "",
        ]
        if report.failures:
            lines.append("## Failures")
            for f in report.failures:
                files = ", ".join(f"`{p}`" for p in f.affected_files) or "N/A"
                lines.extend(
                    [
                        f"- **[{f.category.value}]** {f.summary}",
                        f"  - Files: {files}",
                        f"  - Suggested fix: {f.suggested_fix}",
                    ]
                )
            lines.append("")
        if report.summary_markdown:
            lines.extend(["## Details", report.summary_markdown])
        path = self.store.save_artifact(REPORT_ARTIFACT, "\n".join(lines) + "\n", state=state)
        return str(path)

    def run(self, state: ProjectState) -> str:
        target = Path(state.target_dir)
        commands = self._load_commands()
        results: list[CommandResult] = []
        all_ok = True
        last_exit = 0

        for cmd in commands:
            res = self.runner.run(cmd, cwd=target)
            results.append(res)
            if not res.ok:
                all_ok = False
                last_exit = res.exit_code
                break

        raw_transcript = self._format_results(results)
        if all_ok:
            report = VerificationReport(
                passed=True,
                exit_code=0,
                commands_run=[r.command for r in results],
                failures=[],
                summary_markdown="All verification commands passed.\n\n" + raw_transcript,
            )
        else:
            report = complete_structured(
                client=self.llm,
                stage=self.stage,
                system_prompt=CLASSIFY_SYSTEM,
                user_prompt=raw_transcript,
                schema=VerificationReport,
                state=state,
            )
            report.passed = False
            report.exit_code = last_exit or report.exit_code
            report.commands_run = [r.command for r in results]
            if not report.summary_markdown:
                report.summary_markdown = raw_transcript

        return self._save_report(state, report)

    def revise(self, state: ProjectState, feedback: str) -> str:
        self.store.snapshot_artifact(REPORT_ARTIFACT, label="before_rerun")
        return self.run(state)
