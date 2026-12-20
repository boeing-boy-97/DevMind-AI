"""Coding Agent: turns an objective into concrete, verifiable file patches.

Grounding strategy (cheap and predictable):
1. pick a small set of relevant files from the deterministic repo analysis
   (objective keywords, entrypoints, route files), bounded in size
2. send their contents to the model with a strict JSON patch contract
3. return normalised ``{file, find, replace}`` patches — never free-form text
"""
from __future__ import annotations

import os
import re

from agents.base.agent import BaseAgent
from packages.contracts.schemas import AgentResult, AgentTask
from packages.quality.patch import normalize_patches

MAX_FILES = 6
MAX_FILE_CHARS = 3500
MAX_SNIPPET_LINES = 200

PATCH_CONTRACT = """
Return ONLY a fenced ```json block with this exact shape:
{
  "patches": [
    {"file": "relative/path.py", "find": "exact existing lines", "replace": "new lines"}
  ],
  "reasoning": "one paragraph",
  "risks": ["..."]
}
Rules:
- `find` must be an exact substring of the file, copied verbatim, and unique in that file.
- Keep patches minimal; never rewrite a whole file.
- Preserve existing style, imports and public APIs.
- Do not invent files that were not shown to you.
"""


def _rank_files(path: str, analysis: dict | None, objective: str) -> list[str]:
    root = os.path.realpath(path)
    candidates: list[str] = []
    words = {w for w in re.findall(r"[a-zA-Z_][a-zA-Z0-9_]{3,}", objective.lower())}
    skip_parts = {"node_modules", ".git", "tests", "test", "docs", ".devmind-venv", "dist", "build"}

    interesting = set()
    if analysis:
        interesting.update(analysis.get("entrypoints", []))
        interesting.update(r.get("file") for r in analysis.get("routes", []) if r.get("file"))
        for f in analysis.get("files", []):
            interesting.add(f)

    scored: list[tuple[int, str]] = []
    for rel in interesting:
        if not rel or any(part in skip_parts for part in rel.split("/")):
            continue
        if not rel.endswith((".py", ".ts", ".tsx", ".js", ".go")):
            continue
        full = os.path.join(root, rel)
        if not os.path.isfile(full):
            continue
        try:
            size = os.path.getsize(full)
        except OSError:
            continue
        if size > 120_000:
            continue
        name_words = set(re.findall(r"[a-zA-Z_][a-zA-Z0-9_]{3,}", rel.lower()))
        score = len(words & name_words) * 3
        if rel in set((analysis or {}).get("entrypoints", [])):
            score += 2
        score += 1 if size < 20_000 else 0
        scored.append((score, rel))
    scored.sort(key=lambda x: (-x[0], x[1]))
    for _, rel in scored:
        if rel not in candidates:
            candidates.append(rel)
    return candidates[:MAX_FILES]


def _read_snippets(path: str, files: list[str]) -> str:
    chunks = []
    for rel in files:
        full = os.path.join(path, rel)
        try:
            with open(full, "r", encoding="utf-8", errors="ignore") as fh:
                body = fh.read()
        except OSError:
            continue
        lines = body.splitlines()
        snippet = "\n".join(f"{i+1:4d}| {line}" for i, line in enumerate(lines[:MAX_SNIPPET_LINES]))
        chunks.append(f"--- FILE: {rel} ---\n{snippet[:MAX_FILE_CHARS]}")
    return "\n\n".join(chunks)


class CodingAgent(BaseAgent):
    name = "coding"
    role = "coding"
    system_prompt = (
        "You are a senior software engineer making a minimal, safe change to an existing "
        "codebase. You are given real file contents with line numbers. Produce patches that "
        "apply cleanly and keep the test suite green."
    )

    async def run(self, task: AgentTask, path: str | None = None, context: str = "",
                  analysis: dict | None = None) -> AgentResult:
        if not path or not os.path.isdir(path):
            return AgentResult(status="blocked", summary="no workspace to edit",
                               data={"patches": []})
        files = _rank_files(path, analysis, task.objective)
        if not files:
            return AgentResult(status="blocked", summary="no editable source files found",
                               data={"patches": []})
        grounded = (
            f"{context}\n\nOBJECTIVE: {task.objective}\n\n"
            f"FILES IN SCOPE ({len(files)}): {', '.join(files)}\n\n"
            f"{_read_snippets(path, files)}\n\n{PATCH_CONTRACT}"
        )
        result = await super().run(task, grounded)
        patches = normalize_patches(result.data or {})
        result.data = {
            **(result.data or {}),
            "patches": patches,
            "files_considered": files,
        }
        result.evidence.append(f"considered {len(files)} files, produced {len(patches)} patch(es)")
        if not patches:
            result.status = "blocked"
            result.summary = (result.summary or "")[:500] + "\n\n[no applicable patches returned by the model]"
        return result
