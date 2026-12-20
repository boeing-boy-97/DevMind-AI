"""Sandbox policy gateway + ephemeral workspace. Never run untrusted code in API process."""
import subprocess, tempfile, os, shutil
ALLOWED = ["pytest","npm","node","git","python","pip"]
def run_in_sandbox(command: list, timeout: int = 120, cwd: str = None) -> dict:
    if not command or command[0] not in ALLOWED:
        return {"allowed": False, "reason": f"command {command[:1]} not permitted"}
    try:
        r = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return {"allowed": True, "exit_code": r.returncode, "stdout": r.stdout[-4000:], "stderr": r.stderr[-4000:]}
    except subprocess.TimeoutExpired:
        return {"allowed": True, "exit_code": 124, "stderr": "timeout"}
def new_workspace() -> str:
    return tempfile.mkdtemp(prefix="devmind-")
