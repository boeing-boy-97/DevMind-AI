"""Test discovery + execution + machine-readable result parsing."""
from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET

from execution.sandbox.sandbox import SandboxPolicy, run_command
from packages.quality.environment import bootstrap, venv_python


def detect_test_commands(path: str) -> list[dict]:
    """Return candidate test commands, best first. Callers try them in order."""
    import shutil

    candidates: list[dict] = []
    has = lambda name: os.path.exists(os.path.join(path, name))
    if has("package.json"):
        runner = "npm"
        if has("pnpm-lock.yaml") and shutil.which("pnpm"):
            runner = "pnpm"
        elif has("yarn.lock") and shutil.which("yarn"):
            runner = "yarn"
        candidates.append({"command": [runner, "test"], "framework": "vitest/jest", "cwd": path})
        if runner != "npm" and shutil.which("npm"):
            candidates.append({"command": ["npm", "test"], "framework": "vitest/jest", "cwd": path})
        if heuristics_has_python_tests(path):
            pass
    py_cfg = any(has(c) for c in ("pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini", "conftest.py"))
    if (py_cfg or os.path.isdir(os.path.join(path, "tests")) or os.path.isdir(os.path.join(path, "test"))
            or heuristics_has_python_tests(path)) \
            and shutil.which("python3"):
        candidates.append({"command": ["python3", "-m", "pytest", "--tb=short", "--maxfail=5", "-p", "no:cacheprovider"],
                           "framework": "pytest", "cwd": path})
    if has("go.mod") and shutil.which("go"):
        candidates.append({"command": ["go", "test", "./..."], "framework": "go test", "cwd": path})
    available = [c for c in candidates if shutil.which(c["command"][0])]
    return available or candidates


def heuristics_has_python_tests(path: str) -> bool:
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__", ".venv", "dist", "build")]
        if any(f.startswith("test_") and f.endswith(".py") for f in files):
            return True
    return False


def detect_test_command(path: str) -> dict | None:
    candidates = detect_test_commands(path)
    return candidates[0] if candidates else None


def parse_pytest(output: str) -> dict:
    result = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0, "failures": []}
    for key, pattern in (
        ("passed", r"(\d+) passed"),
        ("failed", r"(\d+) failed"),
        ("errors", r"(\d+) error"),
        ("skipped", r"(\d+) skipped"),
    ):
        m = re.search(pattern, output)
        if m:
            result[key] = int(m.group(1))
    for block in re.finditer(r"_{5,}\s+(\S+)\s+_{5,}\n(.*?)(?=\n_{5,}|\n=+ |\Z)", output, re.S):
        body = block.group(2)
        message = ""
        for line in body.splitlines():
            if line.strip().startswith("E "):
                message = line.strip()[2:][:300]
                break
        location = ""
        loc = re.search(r"^([\w./\-]+\.py):(\d+):", body, re.M)
        if loc:
            location = f"{loc.group(1)}:{loc.group(2)}"
        result["failures"].append({"test": block.group(1), "message": message, "location": location})
    if not any(result[k] for k in ("passed", "failed", "errors", "skipped")):
        if re.search(r"error during collection|ImportError|ModuleNotFoundError", output):
            result["errors"] = 1
        else:
            # count progress characters across pytest's progress line(s)
            for line in output.splitlines():
                m = re.match(r"^([.sFEx]+)\s*(?:\[\s*\d+%\]|$)", line.strip())
                if m:
                    result["passed"] += m.group(1).count(".") + m.group(1).count("s")
    return result


def parse_junit(path: str) -> dict | None:
    try:
        tree = ET.parse(path)
    except Exception:
        return None
    root = tree.getroot()
    suites = root.findall("testsuite") or [root]
    result = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0, "failures": []}
    for suite in suites:
        for case in suite.findall("testcase"):
            name = f"{case.get('classname', '')}::{case.get('name', '')}".strip(":")
            if case.find("failure") is not None or case.find("error") is not None:
                node = case.find("failure") if case.find("failure") is not None else case.find("error")
                result["failed"] += 1
                result["failures"].append({"test": name, "message": (node.get("message") or "")[:300],
                                           "location": case.get("file", "")})
            elif case.find("skipped") is not None:
                result["skipped"] += 1
            else:
                result["passed"] += 1
    return result


def parse_output(output: str, framework: str = "") -> dict:
    parsed = parse_pytest(output)
    if parsed["passed"] or parsed["failed"] or parsed["errors"] or parsed["skipped"]:
        return parsed
    if re.search(r"error during collection|ModuleNotFoundError|ImportError", output):
        return {**parsed, "errors": max(1, parsed["errors"])}
    passed = len(re.findall(r"✓|PASS", output))
    failed = len(re.findall(r"✗|FAIL", output))
    return {"passed": passed, "failed": failed, "errors": 0, "skipped": 0,
            "failures": [{"test": "unknown", "message": line[:300], "location": ""}
                         for line in output.splitlines() if "FAIL" in line][:10]}


def run_tests(path: str, policy: SandboxPolicy | None = None, timeout: int = 300) -> dict:
    """Detect and execute the repo's test suite in the sandbox, with runner fallback."""
    candidates = detect_test_commands(path)
    if not candidates:
        return {"ran": False, "reason": "no supported test suite detected", "framework": None,
                "passed": 0, "failed": 0, "failures": [], "ok": False}
    policy = policy or SandboxPolicy(timeout_s=timeout, memory_mb=2048, network=False)
    attempts = []
    bootstrap_info = None
    # Use the bootstrap venv when one already exists, else the system interpreter.
    py = venv_python(path)
    env = {"PYTHONPATH": os.path.realpath(path), "PIP_NO_INPUT": "1",
           "VIRTUAL_ENV": os.path.join(os.path.realpath(path), ".devmind-venv") if py else ""}
    for detected in candidates[:2]:
        command = list(detected["command"])
        if py and command[0] in ("python3", "python"):
            command[0] = py
        res = run_command(command, cwd=path, policy=policy, env=env)
        attempts.append({"command": " ".join(detected["command"]), "exit_code": res.exit_code})
        # 127 = runner binary missing → try the next candidate
        if res.exit_code != 127:
            parsed = parse_output(res.stdout + "\n" + res.stderr, detected["framework"])
            parsed.update({
                "ran": True,
                "framework": detected["framework"],
                "command": " ".join(detected["command"]),
                "attempts": attempts,
                "exit_code": res.exit_code,
                "duration_ms": res.duration_ms,
                "backend": res.backend,
                "timed_out": res.timed_out,
                "output_tail": (res.stdout + res.stderr)[-3000:],
                "ok": res.exit_code == 0 and parsed["failed"] == 0,
            })
            if res.denied_reason:
                parsed["ran"] = False
                parsed["reason"] = res.denied_reason
            # Missing dependencies show up as collection errors: install, then retry once.
            if (not parsed["ok"] and parsed["passed"] == 0
                    and os.environ.get("DEVMIND_AUTO_BOOTSTRAP", "1") == "1"):
                bootstrap_info = bootstrap(path)
                if bootstrap_info.get("ran"):
                    parsed["bootstrap"] = {k: v for k, v in bootstrap_info.items() if k != "attempts"}
                    new_py = venv_python(path)
                    retry_env = {**env}
                    if new_py:
                        retry_env["VIRTUAL_ENV"] = os.path.join(os.path.realpath(path), ".devmind-venv")
                        command[0] = new_py
                    retry = run_command(command, cwd=path, policy=policy, env=retry_env)
                    retried = parse_output(retry.stdout + "\n" + retry.stderr, detected["framework"])
                    if not (retried["passed"] or retried["failed"] or retried["errors"]) \
                            and "No module named" in (retry.stderr + retry.stdout):
                        retried["errors"] = 1
                    if retried["passed"] or retried["failed"] or retried["errors"]:
                        retried.update({
                            "ran": True, "framework": detected["framework"],
                            "command": " ".join(command), "attempts": attempts,
                            "exit_code": retry.exit_code, "duration_ms": retry.duration_ms,
                            "backend": retry.backend, "timed_out": retry.timed_out,
                            "output_tail": (retry.stdout + retry.stderr)[-3000:],
                            "ok": retry.exit_code == 0 and retried["failed"] == 0,
                            "bootstrap": parsed["bootstrap"],
                        })
                        return retried
            return parsed
    return {"ran": False, "reason": "no available test runner (missing binaries)",
            "framework": candidates[0]["framework"], "attempts": attempts,
            "passed": 0, "failed": 0, "failures": [], "ok": False}
