# Execution & Quality Layer

How DevMind actually runs code, tests and scans for a foreign repository.

## Sandbox (`execution/sandbox/sandbox.py`)

Untrusted code never runs inside the API process.

| Control | Docker backend | Subprocess fallback |
|---|---|---|
| Network | `--network none` (opt-in bridge) | no network tools reachable |
| Memory | `--memory` + swap equal (no overcommit) | OS limits |
| CPU | `--cpus` | OS limits |
| PIDs | `--pids-limit` | process group kill |
| Filesystem | read-only root, tmpfs `/tmp`, workspace rw | workspace only |
| Privileges | `--cap-drop ALL`, `no-new-privileges` | no sudo/`su` |
| Secrets | env allowlist + secret-name filter | same allowlist |

Allow-listed binaries only. Dangerous patterns (`rm -rf /`, fork bombs, network tools, `chmod 777`) are rejected with a reason before execution. Timeouts kill the process group / container and return `exit_code: 124`.

## Git isolation (`execution/git/gitops.py`)

Each agent gets its own branch **and worktree**: `devmind/<workflow>/agent/<agent>`. Parallel agents never contend for an index. Tokens are injected via per-command `http.extraHeader` — never persisted. All calls run with `GIT_TERMINAL_PROMPT=0`.

## Environment bootstrap (`packages/quality/environment.py`)

A fresh clone is not runnable. Bootstrap builds `.devmind-venv` (or `node_modules`) inside the workspace:

1. `pip install -e ".[test]"` → fallback `pip install -e .`
2. requirements files (`requirements.txt`, `requirements/{dev,test,tests}.txt`)
3. declared test deps from `[project.optional-dependencies]` and PEP 735 `[dependency-groups]` (bracket-depth parser, handles `pkg[extra]`)
4. `pytest` always present

Network is enabled **only** for this phase, and it is time-bounded.

## Test execution (`packages/quality/test_runner.py`)

- detects runner: pnpm/yarn/npm → pytest → go test, with fallback when a binary is missing (exit 127)
- runs with the venv interpreter when one exists
- parses pytest summary lines, progress dots, failures (test name, message, `file:line`)
- one automatic bootstrap + retry when collection fails on imports
- returns `ok` only when exit code is 0 **and** zero failures

## Security scanner (`packages/quality/security_scanner.py`)

14 rules across critical/high/medium/low, each with evidence (redacted) and remediation.
Test fixtures are demoted one-to-two severities; `# devmind:ignore SEC004` suppresses a specific rule.
Dependencies (`.devmind-venv`, `site-packages`) are never scanned.
Score = 100 − weighted findings; grade A–F; `passed` requires zero critical and zero high.

## Engineering pipeline (`agents/orchestrator/engineering.py`)

`clone → analyse → baseline tests + scan → worktree → agent triage → bounded patch loop (re-verified) → commit → push → PR → report`

Every run returns `steps[]` (status + detail), `verification{}` (tests + security), `changed_files[]`, `pull_request{}`, `cost_usd`, `duration_ms`, and a one-line engineering report.
