"""Base agent: system instructions, model selection, tool perms, budgets, retries.

Agents are grounded: callers pass deterministic `context` (repo analysis, test
output, scanner findings) so the model reasons over facts instead of guessing.
"""
from __future__ import annotations

import json
import re
import time

from packages.contracts.schemas import AgentResult, AgentTask
from packages.model_router.router import router


class BaseAgent:
    name = "base"
    role = "general"
    model_task_type = "coding"
    system_prompt = "You are a DevMind AI engineering agent. Answer with concrete, verifiable engineering decisions."
    token_budget = 8000
    time_limit_s = 300
    max_retries = 3

    def build_prompt(self, task: AgentTask, context: str = "") -> str:
        criteria = "\n".join(f"- {c}" for c in task.acceptance_criteria) or "- none specified"
        return (
            f"{self.system_prompt}\n\n"
            f"AGENT: {self.name}  ROLE: {self.role}\n"
            f"OBJECTIVE: {task.objective}\n"
            f"ACCEPTANCE CRITERIA:\n{criteria}\n"
            f"ALLOWED TOOLS: {', '.join(task.allowed_tools) or 'read-only'}\n"
            + (f"\nGROUNDING CONTEXT:\n{context}\n" if context else "")
            + "\nReply with a short markdown summary, then a fenced ```json block with "
              '{"status":"completed|blocked","decisions":[...],"risks":[...],"next_steps":[...]} if applicable.'
        )

    async def run(self, task: AgentTask, context: str = "") -> AgentResult:
        started = time.time()
        last_error = ""
        for attempt in range(1, self.max_retries + 1):
            if time.time() - started > self.time_limit_s:
                return AgentResult(status="failed", summary="time budget exceeded", errors=["timeout"])
            try:
                resp = await router.complete(
                    self.role, self.build_prompt(task, context),
                    context={"workflow_id": task.workflow_id, "agent": self.name,
                             "channel": task.channel})
                text = resp.get("text", "")
                data = extract_json(text)
                return AgentResult(
                    status="completed",
                    summary=text.strip()[:4000],
                    evidence=[f"model={resp.get('model')}", f"provider={resp.get('provider')}",
                              f"tokens={resp.get('usage', {}).get('total_tokens', 0)}"],
                    data=data,
                )
            except Exception as exc:  # noqa: BLE001 - retried then surfaced
                last_error = str(exc)
                if attempt < self.max_retries:
                    time.sleep(min(2 ** attempt * 0.2, 2))
        return AgentResult(status="failed", summary=last_error, errors=[last_error])


def extract_json(text: str) -> dict:
    """Pull the first fenced JSON block (or bare object) out of a model reply."""
    blocks = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = blocks + re.findall(r"(\{.*\})", text, re.S)
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue
    return {}
