# API Specification
REST + SSE/WebSocket for live updates. Versioned /api/v1. Pydantic validation, idempotency keys, tracing, pagination, standard errors, signed webhooks, rate limits.
Groups: /auth /users /workspaces /projects /repositories /agents /workflows /tasks /artifacts /testing /debugging /security /deployments /billing
Key endpoints:
POST /api/v1/projects, GET /api/v1/projects, GET /api/v1/projects/{id}
POST /api/v1/workflows, GET /api/v1/workflows/{id}, POST /api/v1/workflows/{id}/cancel, GET /api/v1/workflows/{id}/events
GET /api/v1/agents, GET /api/v1/agents/{id}/tasks
POST /api/v1/repositories/connect, GET /api/v1/repositories/{id}/analysis
POST /api/v1/testing/run, POST /api/v1/debugging/analyse
GET /api/v1/artifacts/{id}, POST /api/v1/deployments

## Execution & Quality endpoints (implemented)

### `POST /api/v1/engineering/runs`
Start a Mode-B engineering run. Runs in the background; poll the GET endpoint.

```json
{"repo_url": "https://github.com/owner/repo", "objective": "Harden auth and verify tests", "open_pr": true, "project_id": "optional-uuid"}
```
→ `201/200` `{"id": "...", "status": "QUEUED", "repo_url": "..."}`

### `GET /api/v1/engineering/runs/{id}`
```json
{
  "id": "...", "status": "COMPLETED | RUNNING | QUEUED | BLOCKED | FAILED",
  "report": {
    "steps": [{"step": "baseline_tests", "status": "ok", "detail": "297 passed / 0 failed"}],
    "analysis": {"file_count": 40, "loc": 2014, "frameworks": [], "routes": []},
    "verification": {
      "tests": {"ran": true, "ok": true, "passed": 297, "failed": 0, "failures": [], "bootstrap": {"ecosystem": "python"}},
      "security": {"score": 98, "grade": "A", "counts": {"critical": 0, "high": 0}, "findings": []}
    },
    "changed_files": [], "repair_attempts": 0,
    "pull_request": {"number": 12, "url": "...", "simulated": false},
    "cost_usd": 0.004, "duration_ms": 22118, "report": "one-line summary"
  }
}
```

### `POST /api/v1/repositories/analyse`
`{"repo_url"?: string, "path"?: string, "project_id"?: string, "persist"?: bool}` → deterministic analysis
(`languages`, `frameworks`, `dependencies`, `entrypoints`, `routes`, `tests`, `risk_signals`, `summary`).
`502` when GitHub is unreachable, `422` for an unusable path.

### `POST /api/v1/testing/run`
`{"repo_url"?, "path"?, "project_id"?}` → executed suite: `ran`, `ok`, `passed`, `failed`, `errors`, `failures[]`, `output_tail`, `bootstrap`.

### `POST /api/v1/security/scan`
`{"path"?, "repo_url"?}` → `score`, `grade`, `passed`, `counts`, `findings[]` (evidence redacted).

### `POST /api/v1/debugging/analyse`
`{"error": "<traceback>", "path"?}` → `analysis.error_type`, `message`, `frames[]`, `suspect_file`, `suspect_line`.

### `GET /api/v1/github/repository?repo_url=…`
→ `full_name`, `default_branch`, `private`, `stars`, `branches[]`, `live`.

### `POST /api/v1/github/pull-requests`
`{"repo_url", "head", "base", "title", "body"}` → `number`, `url`, `simulated`.
