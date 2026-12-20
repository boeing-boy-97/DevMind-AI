"""Debugging Agent: parses traces, reads the suspect file, proposes a minimal patch."""
from __future__ import annotations

import os

from agents.base.agent import BaseAgent
from packages.contracts.schemas import AgentResult, AgentTask
from packages.quality.trace_parser import parse_trace


class DebuggingAgent(BaseAgent):
    name = "debugging"
    role = "debugging"
    system_prompt = (
        "You are a root-cause analysis specialist. Produce: (1) root cause, (2) minimal patch "
        "as a unified diff, (3) a regression test. Be specific about file and line. If evidence "
        "is insufficient, say exactly which information you need."
    )

    async def run(self, task: AgentTask, trace: str = "", path: str | None = None, context: str = "") -> AgentResult:
        trace = trace or context
        parsed = parse_trace(trace)
        source_excerpt = ""
        if path and parsed["suspect_file"]:
            candidate = os.path.join(path, parsed["suspect_file"].lstrip("/"))
            if os.path.isfile(candidate):
                with open(candidate, "r", encoding="utf-8", errors="ignore") as fh:
                    lines = fh.read().splitlines()
                line = parsed["suspect_line"] or 1
                lo, hi = max(0, line - 25), min(len(lines), line + 25)
                source_excerpt = "\n".join(f"{i+1:4d}| {lines[i]}" for i in range(lo, hi))
                parsed["source_excerpt"] = source_excerpt

        grounded = (
            f"ERROR TYPE: {parsed['error_type']}\nMESSAGE: {parsed['message']}\n"
            f"SUSPECT: {parsed['suspect_file']}:{parsed['suspect_line']}\n"
            f"FRAMES: {parsed['frames'][:8]}\n"
            + (f"\nSOURCE EXCERPT:\n{source_excerpt}\n" if source_excerpt else "")
            + f"\nTRACE:\n{parsed['excerpt']}"
        )
        result = await super().run(task, grounded)
        result.data = {**parsed, **(result.data or {})}
        result.evidence.append(f"parsed {len(parsed['frames'])} frames from trace")
        return result
