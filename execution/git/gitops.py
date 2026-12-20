"""Git operations: isolated worktrees per agent, commits, diffs, push and PR prep.

Every agent works on its own branch inside its own worktree so parallel agents
never fight over an index. All git calls are bounded by a timeout and never
prompt for credentials (GIT_TERMINAL_PROMPT=0).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

GIT_TIMEOUT = 120


class GitError(RuntimeError):
    pass


def _run(repo: str, *args: str, check: bool = True, timeout: int = GIT_TIMEOUT,
         token: str | None = None) -> subprocess.CompletedProcess:
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_AUTHOR_NAME": "DevMind AI",
        "GIT_AUTHOR_EMAIL": "agent@devmind.ai",
        "GIT_COMMITTER_NAME": "DevMind AI",
        "GIT_COMMITTER_EMAIL": "agent@devmind.ai",
    }
    cmd = ["git", *args]
    # Inject a short-lived token without ever writing it to .git/config.
    if token and args and args[0] in {"clone", "fetch", "pull", "push", "ls-remote"}:
        env["GIT_ASKPASS"] = "true"
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.extraHeader"
        env["GIT_CONFIG_VALUE_0"] = f"Authorization: Bearer {token}"
    proc = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, timeout=timeout, env=env)
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed ({proc.returncode}): {(proc.stderr or proc.stdout)[-800:]}")
    return proc


def _slug(text: str, limit: int = 40) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", text.strip()).strip("-").lower()
    return (cleaned or "workspace")[:limit]


def branch_name(workflow_id: str, agent: str) -> str:
    return f"devmind/{_slug(workflow_id, 16)}/agent/{_slug(agent)}"


def clone(repo_url: str, dest: str | None = None, depth: int = 1, token: str | None = None) -> str:
    """Shallow-clone a repository into an ephemeral workspace."""
    dest = dest or tempfile.mkdtemp(prefix="devmind-repo-")
    url = _authenticated_url(repo_url, token)
    _run(tempfile.gettempdir(), "clone", "--depth", str(depth), url, dest, token=token, timeout=300)
    return dest


def _authenticated_url(repo_url: str, token: str | None) -> str:
    if not token or not repo_url.startswith("https://"):
        return repo_url
    return repo_url.replace("https://", f"https://x-access-token:{token}@", 1)


def open_repo(path: str) -> bool:
    """True for a normal clone *and* for linked worktrees (where .git is a file)."""
    return os.path.exists(os.path.join(path, ".git"))


def create_worktree(repo: str, workflow_id: str, agent: str, base: str = "HEAD") -> dict:
    """Create an isolated branch + worktree for one agent."""
    _run(repo, "fetch", "--all", "--prune", check=False)
    branch = branch_name(workflow_id, agent)
    path = os.path.join(tempfile.gettempdir(), f"wt-{_slug(workflow_id, 12)}-{_slug(agent, 20)}")
    if os.path.exists(path):
        remove_worktree(repo, path)
    existing = _run(repo, "branch", "--list", branch, check=False).stdout.strip()
    if existing:
        _run(repo, "worktree", "add", path, branch)
    else:
        _run(repo, "worktree", "add", "-b", branch, path, base)
    return {"branch": branch, "path": path}


def remove_worktree(repo: str, path: str) -> None:
    _run(repo, "worktree", "remove", "--force", path, check=False)
    shutil.rmtree(path, ignore_errors=True)
    _run(repo, "worktree", "prune", check=False)


def status(path: str) -> list[str]:
    out = _run(path, "status", "--porcelain", check=False).stdout
    return [line for line in out.splitlines() if line.strip()]


def changed_files(path: str, base: str = "HEAD") -> list[str]:
    """All pending changes vs `base`, including untracked files."""
    if not open_repo(path):
        return []
    out = _run(path, "status", "--porcelain", "-uall", check=False).stdout
    files = []
    for line in out.splitlines():
        if len(line) > 3:
            files.append(line[3:].strip().strip('"'))
    return files


def diff(path: str, base: str = "HEAD", max_chars: int = 24_000) -> str:
    out = _run(path, "diff", base, check=False).stdout
    return out[:max_chars]


def commit_all(path: str, message: str) -> dict:
    """Stage everything and commit. Returns hash + files touched."""
    if not open_repo(path):
        return {"committed": False, "files": [], "reason": "not a git repository"}
    files = status(path)
    if not files:
        return {"committed": False, "files": [], "reason": "no changes"}
    _run(path, "add", "-A")
    _run(path, "commit", "-m", message, check=False)
    sha = _run(path, "rev-parse", "--short", "HEAD", check=False).stdout.strip()
    return {"committed": True, "sha": sha, "files": files}


def push(path: str, branch: str, token: str | None = None, remote: str = "origin") -> dict:
    proc = _run(path, "push", "-u", remote, branch, check=False, token=token)
    return {"ok": proc.returncode == 0, "branch": branch, "stderr": proc.stderr[-500:]}


def revert_all(path: str) -> dict:
    """Discard every uncommitted change in a worktree (used when a patch regresses tests)."""
    if not open_repo(path):
        return {"ok": False, "reason": "not a git repository"}
    _run(path, "checkout", "--", ".", check=False)
    _run(path, "clean", "-fd", check=False)
    return {"ok": True, "clean": changed_files(path) == []}


def current_branch(path: str) -> str:
    return _run(path, "rev-parse", "--abbrev-ref", "HEAD", check=False).stdout.strip()


def default_branch(path: str) -> str:
    proc = _run(path, "symbolic-ref", "refs/remotes/origin/HEAD", check=False)
    if proc.returncode == 0 and "/" in proc.stdout:
        return proc.stdout.strip().rsplit("/", 1)[-1]
    return "main"
