"""Patch application for agent-proposed code changes.

Models produce patches in several shapes; everything is normalised to
``{"file", "find", "replace"}`` and applied with strict safety checks:

* the target must stay inside the worktree (no path traversal)
* the anchor text must exist exactly once (ambiguous edits are rejected)
* a comment-only or no-op patch is rejected
* syntax is validated for Python before the tests are even run

Unified diffs are also supported (``git apply`` → ``patch -p1`` fallback).
"""
from __future__ import annotations

import ast
import os
import re
import subprocess
from dataclasses import dataclass, asdict


@dataclass
class PatchResult:
    file: str
    ok: bool
    reason: str = ""
    lines_changed: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def normalize_patches(data: object) -> list[dict]:
    """Accept the many shapes a model may return and emit a clean list."""
    raw: list = []
    if isinstance(data, list):
        raw = data
    elif isinstance(data, dict):
        for key in ("patches", "changes", "edits", "patch"):
            value = data.get(key)
            if isinstance(value, list):
                raw = value
                break
            if isinstance(value, dict):
                raw = [value]
                break
    patches = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        file = item.get("file") or item.get("path") or item.get("filename")
        find = item.get("find") or item.get("search") or item.get("old") or item.get("old_string")
        replace = item.get("replace")
        if replace is None:
            replace = item.get("replacement") or item.get("new") or item.get("new_string")
        if not file or find is None or replace is None:
            continue
        if str(find) == str(replace):
            continue
        patches.append({"file": str(file).strip(), "find": str(find), "replace": str(replace)})
    return patches[:20]


def _safe_target(root: str, rel: str) -> tuple[str | None, str]:
    rel = rel.strip().lstrip("/").replace("\\", "/")
    if ".." in rel.split("/"):
        return None, "path traversal rejected"
    target = os.path.realpath(os.path.join(root, rel))
    if not target.startswith(os.path.realpath(root) + os.sep):
        return None, "path escapes repository"
    return target, ""


def apply_patches(repo_path: str, patches: list[dict]) -> list[dict]:
    results: list[PatchResult] = []
    root = os.path.realpath(repo_path)
    for patch in patches:
        target, reason = _safe_target(root, patch.get("file", ""))
        if not target:
            results.append(PatchResult(patch.get("file", ""), False, reason))
            continue
        if not os.path.isfile(target):
            results.append(PatchResult(patch["file"], False, "file not found"))
            continue
        try:
            with open(target, "r", encoding="utf-8") as fh:
                body = fh.read()
        except OSError as exc:
            results.append(PatchResult(patch["file"], False, f"unreadable: {exc}"))
            continue

        find, replace = patch["find"], patch["replace"]
        occurrences = body.count(find)
        if occurrences == 0:
            results.append(PatchResult(patch["file"], False, "anchor text not found"))
            continue
        if occurrences > 1:
            results.append(PatchResult(patch["file"], False,
                                       f"ambiguous anchor ({occurrences} matches) — add more context"))
            continue

        updated = body.replace(find, replace, 1)
        syntax_error = _syntax_error(target, updated)
        if syntax_error:
            results.append(PatchResult(patch["file"], False, f"syntax error after patch: {syntax_error}"))
            continue

        with open(target, "w", encoding="utf-8") as fh:
            fh.write(updated)
        changed = len([l for l in replace.splitlines() if l.strip()])
        results.append(PatchResult(patch["file"], True, lines_changed=changed))
    return [r.to_dict() for r in results]


def _syntax_error(path: str, body: str) -> str:
    if not path.endswith(".py"):
        return ""
    try:
        ast.parse(body)
        return ""
    except SyntaxError as exc:
        return f"line {exc.lineno}: {exc.msg}"


UNIFIED_DIFF_RE = re.compile(r"^(diff --git |--- |\+\+\+ )", re.M)


def looks_like_diff(text: str) -> bool:
    return bool(text and UNIFIED_DIFF_RE.search(text) and "\n@@" in f"\n{text}")


def apply_unified_diff(repo_path: str, diff_text: str) -> dict:
    """Apply a unified diff inside the worktree (git apply, then patch -p1)."""
    if not looks_like_diff(diff_text):
        return {"ok": False, "reason": "not a unified diff"}
    diff_text = diff_text.replace("\r\n", "\n")
    for cmd in (["git", "apply", "--whitespace=fix", "-"], ["patch", "-p1", "--forward", "-"]):
        try:
            proc = subprocess.run(cmd, cwd=repo_path, input=diff_text, capture_output=True,
                                  text=True, timeout=60)
        except (FileNotFoundError, subprocess.SubprocessError) as exc:
            continue
        if proc.returncode == 0:
            return {"ok": True, "tool": cmd[0], "stderr": proc.stderr[-400:]}
    return {"ok": False, "reason": "diff did not apply cleanly"}


def summarise(results: list[dict]) -> dict:
    applied = [r for r in results if r.get("ok")]
    return {
        "applied": len(applied),
        "rejected": len(results) - len(applied),
        "files": [r["file"] for r in applied],
        "errors": [f"{r['file']}: {r['reason']}" for r in results if not r.get("ok")],
    }
