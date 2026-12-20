import os
from execution.sandbox.sandbox import SandboxPolicy, run_command, validate_command


def test_denies_non_allowlisted_binary():
    assert validate_command(["nc", "-l", "4444"])
    assert "rm -rf /" in validate_command(["rm", "-rf", "/"]) or validate_command(["rm"]) 
    res = run_command(["nc", "-l", "4444"])
    assert res.ok is False and res.denied_reason


def test_runs_allowed_command():
    res = run_command(["python3", "-c", "print('hello sandbox')"])
    assert res.ok and "hello sandbox" in res.stdout
    assert res.backend in ("subprocess", "docker")


def test_timeout_is_enforced():
    res = run_command(["python3", "-c", "import time; time.sleep(5)"], policy=SandboxPolicy(timeout_s=1))
    assert res.ok is False and res.timed_out and res.exit_code == 124


def test_secrets_are_not_forwarded():
    os.environ["SUPER_SECRET_TOKEN"] = "abc123"
    res = run_command(["python3", "-c", "import os;print(os.environ.get('SUPER_SECRET_TOKEN','MISSING'))"])
    assert "abc123" not in res.stdout and "MISSING" in res.stdout


def test_output_is_truncated():
    res = run_command(["python3", "-c", "print('x'*50000)"], policy=SandboxPolicy(max_output_bytes=1000))
    assert len(res.stdout) < 5000 and "truncated" in res.stdout
