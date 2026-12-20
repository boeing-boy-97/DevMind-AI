"""Code Review Agent: reviews an actual diff with deterministic heuristics first."""
from __future__ import annotations

import re

from agents.base.agent import BaseAgent
from packages.contracts.schemas import AgentResult, AgentTask

RISKY_PATTERNS = [
    (r"console\.log\(|print\(", "debug output left in"),
    (r"TODO|FIXME", "unresolved TODO"),
    (r"except\s*:\s*pass", "silently swallowed exception"),
    (r"verify\s*=\s*False", "TLS verification disabled"),
    (r"\beval\(|\bexec\(", "dynamic execution"),
    (r"password\s*=\s*[\"']", "hardcoded credential"),
]


def review_diff(diff: str) -> dict:
    added = [l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
    removed = [l[1:] for l in diff.splitlines() if l.startswith("-") and not l.startswith("---")]
    flags = []
    for line in added:
        for pattern, reason in RISKY_PATTERNS:
            if re.search(pattern, line):
                flags.append({"issue": reason, "line": line.strip()[:160]})
    files = re.findall(r"^\+\+\+ b/(.+)$", diff, re.M)
    has_tests = any("test" in f.lower() for f in files)
    score = 100 - min(60, len(flags) * 6) - (15 if not has_tests else 0) - min(15, max(0, len(added) - 400) // 40)
    return {
        "files_changed": files,
        "lines_added": len(added),
        "lines_removed": len(removed),
        "flags": flags[:25],
        "has_tests": has_tests,
        "score": max(0, score),
        "verdict": "approve" if score >= 80 and not flags else "request_changes" if score < 60 else "comment",
    }


class CodeReviewAgent(BaseAgent):
    name = "code_review"
    role = "code_review"
    system_prompt = (
        "You are a strict but fair staff engineer reviewing a pull request diff. Comment on "
        "correctness, security, tests and maintainability. Cite concrete lines. End with "
        "APPROVE or REQUEST CHANGES."
    )

    async def run(self, task: AgentTask, diff: str = "", context: str = "") -> AgentResult:
        diff = diff or ""
        heuristics = review_diff(diff)
        grounded = (
            f"{context}\n\nDIFF STATS: {heuristics['lines_added']}+ / {heuristics['lines_removed']}- "
            f"across {len(heuristics['files_changed'])} files; tests changed: {heuristics['has_tests']}\n"
            f"HEURISTIC FLAGS: {heuristics['flags']}\n\nDIFF:\n{diff[:12000]}"
        )
        result = await super().run(task, grounded)
        result.data = {**heuristics, **(result.data or {})}
        result.evidence.append(f"reviewed {heuristics['lines_added']} added lines")
        return result
