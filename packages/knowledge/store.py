"""Knowledge store: engineering artifacts become searchable memory.

Reports, decisions and notes are stored with a plain-text body so retrieval works
without a vector database. Ranking = term coverage in title/summary/body, with a
recency tie-break. Deliberately dependency-free and deterministic.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field, asdict

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "with", "is",
    "are", "was", "were", "how", "what", "why", "when", "do", "does", "did",
    "it", "this", "that", "from", "by", "at", "as", "be", "we", "our", "you",
}
KINDS = {"report", "decision", "note", "runbook", "incident"}


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9_]+", (text or "").lower())
            if len(t) > 2 and t not in STOPWORDS]


@dataclass
class Entry:
    id: str
    kind: str
    title: str
    summary: str = ""
    body: str = ""
    tags: list[str] = field(default_factory=list)
    project_id: str | None = None
    source_id: str = ""
    content: dict = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return asdict(self)


def build_body(title: str, summary: str, content: dict | str | None) -> str:
    """Flatten structured content into searchable text."""
    parts = [title or "", summary or ""]
    if isinstance(content, dict):
        for value in content.values():
            if isinstance(value, (str, int, float)):
                parts.append(str(value))
            elif isinstance(value, list):
                parts.extend(str(v) for v in value[:50] if isinstance(v, (str, int, float)))
            elif isinstance(value, dict):
                for sub in value.values():
                    if isinstance(sub, (str, int, float)):
                        parts.append(str(sub))
    elif isinstance(content, str):
        parts.append(content)
    return "\n".join(p for p in parts if p)


def score(query_tokens: list[str], entry: dict) -> float:
    if not query_tokens:
        return 0.0
    title = entry.get("title", "").lower()
    summary = entry.get("summary", "").lower()
    body = entry.get("body", "").lower()
    tags = " ".join(entry.get("tags") or []).lower()
    total = 0.0
    for token in set(query_tokens):
        if token in title:
            total += 6
        if token in tags:
            total += 4
        if token in summary:
            total += 3
        if token in body:
            total += 1
    coverage = len({t for t in query_tokens if t in (title + summary + body + tags)}) / len(set(query_tokens))
    return total * coverage


def search(entries: list[dict], query: str, kind: str | None = None,
           limit: int = 20) -> list[dict]:
    pool = entries if not kind else [e for e in entries if e.get("kind") == kind]
    tokens = tokenize(query)
    if not tokens:
        return sorted(pool, key=lambda e: e.get("created_at", 0), reverse=True)[:limit]
    ranked = []
    for entry in pool:
        value = score(tokens, entry)
        if value > 0:
            ranked.append((value, entry.get("created_at", 0), entry))
    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [entry for _, _, entry in ranked[:limit]]


def summarize_run(kind: str, report: dict) -> tuple[str, str, list[str]]:
    """Derive a readable title/summary/tags from a pipeline report."""
    name = report.get("name") or report.get("spec", {}).get("name") or report.get("repo_url", "run")
    status = report.get("status", "UNKNOWN")
    tests = report.get("verification", {}).get("tests", {})
    security = report.get("verification", {}).get("security", {})
    title = f"{kind.title()}: {name} — {status}"
    summary = report.get("report", "") or (
        f"{status}: {tests.get('passed', 0)} tests passed, security {security.get('score', 'n/a')}/100")
    tags = [kind, status.lower()]
    tags += [f.lower() for f in (report.get("spec", {}).get("features") or [])][:5]
    if report.get("pull_request"):
        tags.append("pull-request")
    if security.get("counts", {}).get("high"):
        tags.append("security-findings")
    return title[:200], summary[:2000], tags
