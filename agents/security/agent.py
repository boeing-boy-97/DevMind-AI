"""Security Agent: deterministic scan (facts) + model remediation plan (narrative)."""
from __future__ import annotations

from agents.base.agent import BaseAgent
from packages.contracts.schemas import AgentResult, AgentTask
from packages.quality.security_scanner import scan_path


class SecurityAgent(BaseAgent):
    name = "security"
    role = "security"
    system_prompt = (
        "You are an application security reviewer. Using ONLY the provided scanner findings, "
        "triage them (true positive / false positive), assign exploitability, and give a "
        "prioritised remediation plan. Never invent vulnerabilities that are not in the findings."
    )

    async def run(self, task: AgentTask, path: str | None = None, context: str = "") -> AgentResult:
        if not path:
            return await super().run(task, context)
        report = scan_path(path)
        findings_text = "\n".join(
            f"[{f['severity'].upper()}] {f['rule']} {f['title']} — {f['file']}:{f['line']} :: {f['evidence']}"
            for f in report["findings"][:40]
        ) or "No findings."
        grounded = f"{context}\n\nSCANNER SUMMARY: {report['summary']}\nFINDINGS:\n{findings_text}"
        result = await super().run(task, grounded)
        result.data = {**report, **(result.data or {})}
        result.evidence.append(f"scanned {report['files_scanned']} files, score {report['score']}/100")
        result.status = "completed" if report["passed"] else "blocked"
        if not report["passed"]:
            result.errors.append(f"{report['counts']['critical']} critical / {report['counts']['high']} high findings")
        return result
