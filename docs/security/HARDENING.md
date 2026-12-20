# Hardening (Phase 9)

What this phase changed, why, and what is deliberately still open.

## 1. Authentication fails closed

| `DEVMIND_ENV` | Supabase config | Behaviour |
|---|---|---|
| development | none | dev mode: one local principal (`dev-user`), so the demo needs no IdP |
| any | `SUPABASE_JWT_SECRET` | tokens verified locally (HS256/384/512), signature + `exp` required |
| any | `SUPABASE_URL` + anon key | asymmetric keys verified by the IdP (`/auth/v1/user`), result cached 60 s |
| **production** | **none** | **503 on every request** — never "everyone is an owner" |

Rules enforced by `packages/security/tokens.py`:

* a token **must** carry `exp`; a token that never expires is rejected
* algorithm must be on the allow-list (`alg: none` and algorithm confusion refuse)
* `service_role`, `supabase_admin` and `anon` tokens are refused on user endpoints
* the app role is read from `app_metadata.role` (Supabase puts `authenticated` in `role`),
  falling back to `role`
* failures return `401` with `WWW-Authenticate`; role failures return `403`

Before this phase, `auth.py` returned a hardcoded "verified-user" for *any* bearer token.
That was the single largest security hole in the platform.

## 2. Tenant isolation

Every owned row (`projects`, `workflows`, `build_runs`, `engineering_runs`,
`deployments`, `knowledge_entries`, `secrets`) carries `owner_id`, set from the
authenticated principal at creation.

* reads are filtered by owner; cross-tenant ids return **404**, not 403, so ids are not
  probeable
* strict isolation turns on automatically when auth is enforced
  (`DEVMIND_STRICT_ISOLATION=1` forces it in dev for testing)
* legacy rows with an empty owner stay visible in dev only — a real tenant never sees them
* shadowed SQLAlchemy models (`AgentTask`) and background workers bypass request scope by
  design: workers are given the run id, never the caller's identity

Cost/usage telemetry is workspace-level and restricted to `owner`/`admin` roles.

## 3. Rate limiting

`packages/security/ratelimit.py` — token buckets per identity:

| rule | applies to | budget |
|---|---|---|
| `read` | GET/HEAD | 1200/min (burst 240) |
| `write` | other verbs | 240/min (burst 60) |
| `run` | anything that spawns agents/tests/builds/deploys | 120/min (burst 40) |
| `sse` | opening a stream | 60/min |

Plans scale the budget (`free` ×1 → `team` ×20). Identity is the JWT subject, or the client
IP when unauthenticated. Exceeded limits return `429` with `Retry-After` and
`X-RateLimit-*` headers; the API never hangs a caller. `/health` is exempt so probes keep
working when a tenant is throttled.

Streams are additionally capped (`DEVMIND_MAX_STREAMS`, default 4 per identity) because an
open SSE connection is a held thread, not a cheap request.

## 4. Transport and payload guards

* security headers on every response (`nosniff`, `DENY` framing, no-referrer,
  `default-src 'none'`, HSTS when TLS is terminated upstream, `no-store` for `/api/*`)
* request bodies capped (`DEVMIND_MAX_BODY_BYTES`, default 1 MiB) → `413` before parsing
* CORS is the outermost middleware so throttled and rejected responses still parse in the
  browser

## 5. Secrets at rest

`packages/secrets/vault.py`:

* AES-256-GCM, per-record random nonce, associated data binds a ciphertext to its **name**
  (a swapped row fails integrity rather than silently returning the wrong credential)
* only ciphertext, key id and a fingerprint are stored; the API never returns values
* rotation: add `DEVMIND_KEK_V2`, set `DEVMIND_KEK_ACTIVE=V2`, call
  `POST /api/v1/secrets/rotate`; `GET /api/v1/secrets` reports `stale` (rows not yet
  resealed) and `vault.previous_keys`. A configured old key is harmless once `stale` is
  empty — retire it by removing the env var
* unconfigured vault → `503`, never plaintext fallback
* server-side reads go through `get_secret_value()` (agents), not the HTTP surface

## 6. Verification

```bash
pytest                                  # 138 tests
python scripts/load_check.py --duration 5 --concurrency 24 --path /health
```

Observed: 459 req/s at 24 concurrent clients, p50 35 ms / p95 154 ms, 0 errors and 0 5xx;
with the read budget exhausted the same load returns `429` (1,123 of 2,219) while the
server stays healthy — throttling degrades, it does not break.

Live auth checks (production mode, JWT secret set): no token → `401`, valid token → `200`,
`service_role` token → `401`; production with no auth config → `503`.

## Still open (tracked, not hidden)

* the limiter is in-process; multi-instance deployments need the Redis implementation of
  the same `RateLimiter` interface
* secret values are not yet injected into sandboxes — agents read them, builds do not
* audit logs record who/what, but there is no tamper-evident chain or export yet
* no WAF/bot protection in front of the API (deployment concern, not app concern)
