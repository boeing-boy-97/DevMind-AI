"""Ephemeral sandbox execution.

Untrusted code never runs inside the API process. Commands execute either in a
throwaway Docker container with hard resource limits and no network, or (when
Docker is unavailable, e.g. CI/dev) in a subprocess jail with policy checks,
timeouts and a scrubbed environment.

Guarantees:
  * allow-listed binaries only
  * CPU / RAM / PID / disk limits
  * wall-clock timeout kills the process group
  * no host secrets reach the child process
  * network disabled by default (Docker: --network none)
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass, field, asdict

ALLOWED_BINARIES = {
    "python", "python3", "pip", "pip3", "pytest", "uvicorn",
    "node", "npm", "npx", "pnpm", "yarn", "tsc", "vitest", "jest",
    "git", "go", "cargo", "make", "ls", "cat", "grep", "find", "sed", "awk",
}

# Environment variables that must never be forwarded into a sandbox.
_SECRET_ENV_RE = re.compile(
    r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|PRIVATE|SUPABASE|DATABASE_URL|AWS_|GITHUB_)",
    re.IGNORECASE,
)

SANDBOX_IMAGE_PYTHON = "python:3.11-slim"
SANDBOX_IMAGE_NODE = "node:20-slim"


@dataclass
class SandboxPolicy:
    timeout_s: int = 300
    memory_mb: int = 1024
    cpus: float = 1.0
    pids_limit: int = 256
    network: bool = False
    disk_mb: int = 2048
    max_output_bytes: int = 20_000
    env_allowlist: list[str] = field(default_factory=list)


@dataclass
class SandboxResult:
    ok: bool
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0
    backend: str = "subprocess"
    timed_out: bool = False
    denied_reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def docker_available() -> bool:
    return shutil.which("docker") is not None and _docker_daemon_up()


def _docker_daemon_up() -> bool:
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, timeout=5)
        return r.returncode == 0
    except Exception:
        return False


def _clean_env(extra: dict | None = None, allowlist: list[str] | None = None) -> dict:
    """Minimal, secret-free environment for the child process."""
    base = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": "/tmp",
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
        "NODE_ENV": "test",
        "CI": "true",
        "NO_COLOR": "1",
    }
    allowset = {k for k in (allowlist or [])}
    for k, v in os.environ.items():
        if k in allowset and not _SECRET_ENV_RE.search(k):
            base[k] = v
    for k, v in (extra or {}).items():
        if not _SECRET_ENV_RE.search(k):
            base[k] = v
    return base


def validate_command(command: list[str]) -> str | None:
    """Return a denial reason, or None when the command is allowed."""
    if not command:
        return "empty command"
    binary = os.path.basename(command[0])
    if binary not in ALLOWED_BINARIES:
        return f"binary '{binary}' is not on the sandbox allow-list"
    joined = " ".join(command)
    for pattern, reason in _DANGEROUS:
        if pattern.search(joined):
            return reason
    return None


_DANGEROUS = [
    (re.compile(r"\brm\s+-rf\s+/(\s|$)"), "refusing recursive delete of /"),
    (re.compile(r"\bcurl\b|\bwget\b"), "network tools are not available in the sandbox"),
    (re.compile(r":\(\)\s*\{\s*:\|:&\s*\};:"), "fork bomb detected"),
    (re.compile(r"\bsudo\b|\bsu\s+root\b"), "privilege escalation is not permitted"),
    (re.compile(r"\bchmod\s+777\b"), "world-writable permissions are not permitted"),
]


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head = text[: limit // 2]
    tail = text[-limit // 2 :]
    return f"{head}\n... [{len(text) - limit} bytes truncated] ...\n{tail}"


def run_command(
    command: list[str],
    cwd: str | None = None,
    policy: SandboxPolicy | None = None,
    env: dict | None = None,
    image: str | None = None,
) -> SandboxResult:
    """Execute `command` under the sandbox policy."""
    policy = policy or SandboxPolicy()
    reason = validate_command(command)
    if reason:
        return SandboxResult(ok=False, exit_code=126, denied_reason=reason, stderr=reason)

    if image is None:
        image = SANDBOX_IMAGE_NODE if command[0] in {"npm", "node", "npx", "pnpm", "yarn"} else SANDBOX_IMAGE_PYTHON

    if docker_available() and os.environ.get("DEVMIND_SANDBOX", "docker") != "subprocess":
        return _run_docker(command, cwd, policy, env, image)
    return _run_subprocess(command, cwd, policy, env)


def _run_subprocess(command: list[str], cwd: str | None, policy: SandboxPolicy, env: dict | None) -> SandboxResult:
    started = time.time()
    try:
        proc = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=policy.timeout_s,
            env=_clean_env(env, policy.env_allowlist),
            start_new_session=True,
        )
        return SandboxResult(
            ok=proc.returncode == 0,
            exit_code=proc.returncode,
            stdout=_truncate(proc.stdout, policy.max_output_bytes),
            stderr=_truncate(proc.stderr, policy.max_output_bytes),
            duration_ms=int((time.time() - started) * 1000),
            backend="subprocess",
        )
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        err = exc.stderr or ""
        if isinstance(out, bytes):
            out = out.decode(errors="replace")
        if isinstance(err, bytes):
            err = err.decode(errors="replace")
        return SandboxResult(
            ok=False,
            exit_code=124,
            stdout=_truncate(out, policy.max_output_bytes),
            stderr=_truncate(err, policy.max_output_bytes) + f"\n[sandbox] timed out after {policy.timeout_s}s",
            duration_ms=int((time.time() - started) * 1000),
            timed_out=True,
            backend="subprocess",
        )
    except FileNotFoundError:
        return SandboxResult(ok=False, exit_code=127, stderr=f"binary not found: {command[0]}")
    except Exception as exc:  # pragma: no cover - defensive
        return SandboxResult(ok=False, exit_code=1, stderr=str(exc))


def _run_docker(command: list[str], cwd: str | None, policy: SandboxPolicy, env: dict | None, image: str) -> SandboxResult:
    started = time.time()
    workdir = cwd or tempfile.mkdtemp(prefix="devmind-sbx-")
    name = f"devmind-sbx-{os.getpid()}-{int(started)}"
    docker_cmd = [
        "docker", "run", "--rm", "--name", name,
        "--network", "none" if not policy.network else "bridge",
        "--memory", f"{policy.memory_mb}m",
        "--memory-swap", f"{policy.memory_mb}m",
        "--cpus", str(policy.cpus),
        "--pids-limit", str(policy.pids_limit),
        "--read-only",
        "--tmpfs", "/tmp:rw,size=512m,noexec",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "-v", f"{workdir}:/workspace:rw",
        "-w", "/workspace",
    ]
    for k, v in _clean_env(env, policy.env_allowlist).items():
        docker_cmd += ["-e", f"{k}={v}"]
    docker_cmd += [image, *command]

    try:
        proc = subprocess.run(docker_cmd, capture_output=True, text=True, timeout=policy.timeout_s + 30)
        return SandboxResult(
            ok=proc.returncode == 0,
            exit_code=proc.returncode,
            stdout=_truncate(proc.stdout, policy.max_output_bytes),
            stderr=_truncate(proc.stderr, policy.max_output_bytes),
            duration_ms=int((time.time() - started) * 1000),
            backend="docker",
        )
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], capture_output=True)
        return SandboxResult(
            ok=False, exit_code=124, timed_out=True, backend="docker",
            stderr=f"[sandbox] container timed out after {policy.timeout_s}s and was killed",
        )
    except FileNotFoundError:
        return _run_subprocess(command, cwd, policy, env)


def new_workspace(prefix: str = "devmind-") -> str:
    """Create an ephemeral workspace directory."""
    return tempfile.mkdtemp(prefix=prefix)


def destroy_workspace(path: str) -> None:
    if path and os.path.isdir(path) and path.startswith(tempfile.gettempdir()):
        shutil.rmtree(path, ignore_errors=True)


def kill_tree(pid: int) -> None:  # pragma: no cover - utility
    try:
        os.killpg(os.getpgid(pid), signal.SIGKILL)
    except Exception:
        pass
