"""Testing Agent: executes the real suite, then analyses failures."""
from __future__ import annotations

from agents.base.agent import BaseAgent
from packages.contracts.schemas import AgentResult, AgentTask
from packages.quality.test_runner import run_tests


class TestingAgent(BaseAgent):
    name = "testing"
    role = "coding"
    system_prompt = (
        "You are a senior test engineer. Given real test output, identify the root cause, "
        "classify each failure (product bug / flaky test / environment), and specify the "
        "minimal reproduction. Never invent test results — only use the provided output."
    )

    async def run(self, task: AgentTask, path: str | None = None, context: str = "") -> AgentResult:
        if not path:
            return await super().run(task, context)
        report = run_tests(path)
        if not report.get("ran"):
            return AgentResult(status="blocked", summary=report.get("reason", "no test suite"),
                               data=report, errors=[])
        evidence = [f"{report['framework']}: {report['passed']} passed, {report['failed']} failed",
                    f"backend={report['backend']} duration={report['duration_ms']}ms"]
        analysis_context = (
            f"{context}\n\nTEST COMMAND: {report['command']}\n"
            f"RESULT: {report['passed']} passed / {report['failed']} failed / {report['errors']} errors\n"
            f"FAILURES: {report['failures'][:10]}\nOUTPUT TAIL:\n{report['output_tail'][-2000:]}"
        ).strip()
        result = await super().run(task, analysis_context)
        result.evidence.extend(evidence)
        result.data = {**report, **(result.data or {})}
        result.status = "completed" if report["ok"] else "failed"
        if not report["ok"]:
            result.errors.append(f"{report['failed']} failing tests")
        return result
