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


## Streaming (SSE)

### `POST /api/v1/workflows` — now asynchronous
Returns immediately with a queued workflow; execution happens in the background and is streamed.

```json
{"workflow_id": "wf_c7446f9f", "channel": "wf_c7446f9f", "status": "QUEUED", "mode": "build"}
```

Poll `GET /api/v1/workflows/{id}` (`QUEUED → RUNNING → COMPLETED|FAILED`) or subscribe to the stream.

### `GET /api/v1/workflows/{id}/events` · `GET /api/v1/engineering/runs/{id}/events`
`text/event-stream`. Historical events are replayed first, then live events until a terminal one, then `event: done`.

```
data: {"id":1,"channel":"run_x","type":"run.started","repo_url":"…"}
data: {"id":7,"channel":"run_x","type":"step","name":"baseline_tests","status":"ok","detail":"297 passed / 0 failed"}
data: {"id":19,"channel":"run_x","type":"patch.applied","applied":1,"rejected":0,"files":["calc.py"]}
event: done
data: {}
```

### `POST /api/v1/engineering/runs` — new `implement` flag
`{"repo_url","objective","open_pr","implement": true}` runs one Coding-Agent pass that proposes
patches for the objective; if a previously green suite regresses, the change is **reverted**
(`patch.reverted` event) instead of being shipped.


## Builds (Mode A)

### `POST /api/v1/builds`
```json
{"name": "Invoice App", "description": "Track invoices with login",
 "features": ["auth","crud","tests","docker"], "resources": ["invoice"],
 "project_id": "optional-uuid", "publish": false}
```
→ `{"id": "...", "status": "QUEUED", "name": "Invoice App"}` (runs in the background)

### `GET /api/v1/builds/{id}`
```json
{"id": "...", "status": "COMPLETED | BLOCKED | FAILED | RUNNING",
 "spec": {"name": "Invoice App", "features": ["auth"], "resources": ["invoice"], "slug": "invoice-app"},
 "path": "var/builds/build_ab12", "repo_url": "",
 "report": {"steps": [...], "verification": {"tests": {...}, "security": {...}},
            "files": ["backend/app/main.py", "..."], "report": "one-line summary"}}
```

### `GET /api/v1/builds/{id}/files` · `?path=…`
Returns the generated file tree with contents (`path`, `size`, `language`) for the editor.
`404` for unknown builds or files, `400` when `name` is blank.

### `GET /api/v1/builds/{id}/events`
`text/event-stream` — `build.started`, `step`, `build.completed|blocked|failed`, then `event: done`.


## Deployments

### `GET /api/v1/deployments/providers`
```json
{"local": {"available": true, "label": "Local smoke deploy", "detail": "…"},
 "vercel": {"available": false, "label": "Vercel", "detail": "Requires VERCEL_TOKEN…"}}
```

### `POST /api/v1/deployments`
```json
{"build_id": "...", "environment": "preview|staging|production", "provider": "local|vercel", "approve": false}
```
→ `{"id", "status": "deployed|failed|blocked|dry_run", "url", "logs", "detail", "approval_required", "duration_ms"}`

Rules enforced server-side:
- the build must be `COMPLETED` (`409` otherwise)
- `production` without `"approve": true` → `blocked` + `approval_required: true`
- `vercel` without `VERCEL_TOKEN` → `dry_run` (never touches an account)
- unknown environment/provider → `blocked` with an explicit reason

### `GET /api/v1/deployments` · `GET /api/v1/deployments/{id}` · `/events`
History, single deployment with logs, and an SSE stream (`deploy.started`, `deploy.logs`, terminal event).


## Telemetry

### `GET /api/v1/usage/summary`
```json
{"calls": 20, "tokens": 2728, "cost_usd": 0.0, "avg_latency_ms": 0,
 "fallbacks": 0, "free_calls": 20, "budget_usd": 2.0,
 "by_provider": {"stub": {"calls": 20, "tokens": 2728, "cost_usd": 0.0, "avg_latency_ms": 0}},
 "by_model": {...}, "by_task": {...}, "live_session": {...}}
```

### `GET /api/v1/usage/calls?limit=50&channel=wf_xxx`
Recent calls with `task`, `model`, `provider`, `tokens`, `cost_usd`, `latency_ms`, `status`,
`agent`, `channel`, `at`.

## Knowledge Center

### `GET /api/v1/knowledge?q=&kind=&limit=`
Ranked search (`q`) or newest-first listing. Returns `{query, count, entries[]}`.

### `GET /api/v1/knowledge/stats` · `GET /api/v1/knowledge/{id}`
Kind histogram; full entry with structured `content`.

### `POST /api/v1/knowledge`
`{"title", "summary", "body", "kind", "tags"}` — record a decision, note or incident manually.

Reports from builds, engineering runs and workflows are ingested automatically (`source_id` =
run id, idempotent).


## Authentication

Send `Authorization: Bearer <supabase-jwt>`. Without Supabase configuration the API runs in
dev mode as `dev-user`; in production with no configuration every request returns `503`.

| Situation | Status |
|---|---|
| missing/invalid/expired token | `401` |
| `service_role` token on a user endpoint | `401` |
| role not allowed for the operation | `403` |
| tenancy check fails | `404` (ids are not probeable) |
| rate limit exceeded | `429` + `Retry-After` |
| body over `DEVMIND_MAX_BODY_BYTES` | `413` |

## Rate limit headers

Every response carries `X-RateLimit-Rule`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`,
`X-RateLimit-Reset`; a `429` also carries `Retry-After` in seconds.

## Secrets

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/secrets` | `{name, value}` — name `^[A-Z][A-Z0-9_]{1,63}$`; returns metadata only |
| `GET /api/v1/secrets` | metadata, vault info and the list of `stale` (pre-rotation) names |
| `GET /api/v1/secrets/{name}` | metadata; **values are never returned** |
| `DELETE /api/v1/secrets/{name}` | remove |
| `POST /api/v1/secrets/rotate` | re-seal everything under the active key → `{rotated, failed, active_key, remaining_stale}` |

An unconfigured vault answers `503` with `X-Vault: unconfigured`.

## Billing snapshot

`GET /api/v1/billing/usage` (owner/admin) → `{plan, cost_usd, calls, quota_usd, remaining_usd, live_session}`.
`GET /api/v1/usage/summary` and `/usage/calls` are likewise owner/admin only.
