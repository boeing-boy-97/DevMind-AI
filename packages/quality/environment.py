"""Environment bootstrap for foreign repositories.

A cloned repo is rarely runnable as-is: dependencies are missing and the
package itself is not importable. Before tests can be trusted we build the
project environment inside the workspace (never on the host):

  * Python → isolated `.devmind-venv` + editable install + test extras
  * Node   → `npm install` (or pnpm/yarn when locked)

Network is enabled *only* for this install phase, it is bounded in time, and
every attempt is recorded so the report shows exactly what happened.
"""
from __future__ import annotations

import os
import re
import shutil

from execution.sandbox.sandbox import SandboxPolicy, run_command

VENV_DIR = ".devmind-venv"
INSTALL_TIMEOUT = 300


def _has(path: str, *names: str) -> bool:
    return any(os.path.exists(os.path.join(path, n)) for n in names)


def detect_ecosystem(path: str) -> str | None:
    if _has(path, "pyproject.toml", "requirements.txt", "setup.py", "setup.cfg"):
        return "python"
    if _has(path, "package.json"):
        return "node"
    if _has(path, "go.mod"):
        return "go"
    return None


def venv_python(path: str) -> str | None:
    candidate = os.path.join(path, VENV_DIR, "bin", "python")
    return candidate if os.path.exists(candidate) else None


def _extract_list(body: str, start_index: int) -> str:
    """Return the text inside a TOML list starting at `start_index` (which is '[')."""
    depth = 0
    for i in range(start_index, len(body)):
        ch = body[i]
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return body[start_index + 1 : i]
    return body[start_index + 1 :]


def _declared_test_deps(path: str) -> list[str]:
    """Collect test/dev dependency names from pyproject (PEP 621 extras + PEP 735 groups).

    Uses bracket-depth scanning, not a regex, so inline extras like
    `pytest-cov[all]` do not truncate the list.
    """
    manifest = os.path.join(path, "pyproject.toml")
    if not os.path.exists(manifest):
        return []
    try:
        with open(manifest, "r", encoding="utf-8", errors="ignore") as fh:
            body = fh.read()
    except OSError:
        return []

    deps: list[str] = []
    wanted = {"test", "tests", "dev", "typing"}
    for table in ("dependency-groups", "project.optional-dependencies"):
        m = re.search(rf"^\[{re.escape(table)}\]\s*$((?:\n(?!\[).*)*)", body, re.M)
        if not m:
            continue
        section = m.group(1)
        for gm in re.finditer(r"^\s*([A-Za-z0-9_-]+)\s*=\s*(\[)", section, re.M):
            name = gm.group(1).lower()
            if name not in wanted:
                continue
            open_bracket = m.start(1) + gm.start(2)
            raw_list = _extract_list(body, open_bracket)
            for raw in re.findall(r'"([^"]+)"', raw_list):
                dep = re.sub(r"\[.*$", "", raw)
                dep = re.split(r"[<>=!~;\s]", dep)[0]
                if dep and not dep.startswith("-"):
                    deps.append(dep)
    seen, out = set(), []
    for d in deps:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out[:20]


def bootstrap(path: str, allow_network: bool = True, timeout: int = INSTALL_TIMEOUT) -> dict:
    """Install project dependencies into an isolated venv / node_modules."""
    eco = detect_ecosystem(path)
    attempts: list[dict] = []
    if not eco:
        return {"ran": False, "reason": "no supported dependency manifest", "attempts": attempts}

    policy = SandboxPolicy(timeout_s=timeout, memory_mb=3072, network=allow_network, pids_limit=512)
    env = {"PIP_NO_INPUT": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1", "npm_config_audit": "false",
           "npm_config_fund": "false", "CI": "true"}

    def run(cmd: list[str], cwd: str = path) -> bool:
        res = run_command(cmd, cwd=cwd, policy=policy, env=env)
        attempts.append({
            "command": " ".join(cmd), "exit_code": res.exit_code, "ok": res.ok,
            "backend": res.backend, "stderr_tail": res.stderr[-400:],
        })
        return res.ok

    if eco == "python":
        py = venv_python(path)
        if not py:
            if not run(["python3", "-m", "venv", VENV_DIR]):
                return {"ran": False, "reason": "could not create virtualenv", "attempts": attempts,
                        "ecosystem": eco}
            py = venv_python(path)
        if not py:
            return {"ran": False, "reason": "virtualenv missing after creation", "attempts": attempts,
                    "ecosystem": eco}
        installed = False
        for cmd in (
            [py, "-m", "pip", "install", "-q", "-e", ".[test]"],
            [py, "-m", "pip", "install", "-q", "-e", "."],
        ):
            if _has(path, "pyproject.toml", "setup.py", "setup.cfg") and run(cmd):
                installed = True
                break
        for req in ("requirements.txt", "requirements-dev.txt", "requirements/test.txt",
                    "requirements/dev.txt", "requirements-tests.txt"):
            if _has(path, req):
                run([py, "-m", "pip", "install", "-q", "-r", req])
                installed = True
        # The test runner itself must exist inside the venv, and test-only deps are
        # commonly declared outside the package extra.
        run([py, "-m", "pip", "install", "-q", "pytest"])
        for extra in ("dev", "test", "tests"):
            if _has(path, f"requirements/{extra}.txt"):
                run([py, "-m", "pip", "install", "-q", "-r", f"requirements/{extra}.txt"])
        declared = _declared_test_deps(path)
        if declared:
            run([py, "-m", "pip", "install", "-q", *declared])
        if not installed:
            pass
        return {"ran": True, "ecosystem": eco, "python": py, "attempts": attempts,
                "ok": any(a["ok"] for a in attempts)}

    if eco == "node":
        runner = "npm"
        if os.path.exists(os.path.join(path, "pnpm-lock.yaml")) and shutil.which("pnpm"):
            runner = "pnpm"
        elif os.path.exists(os.path.join(path, "yarn.lock")) and shutil.which("yarn"):
            runner = "yarn"
        ok = run([runner, "install", "--no-audit", "--no-fund"])
        return {"ran": True, "ecosystem": eco, "attempts": attempts, "ok": ok}

    return {"ran": False, "reason": f"bootstrap not implemented for {eco}", "attempts": attempts,
            "ecosystem": eco}
