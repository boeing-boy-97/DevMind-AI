# DevMind AI — Autonomous Software Engineering Operating System

> Not a prompt-to-website generator. An AI engineering OS that understands, architects, develops, debugs, tests, secures, optimises and deploys software — for new projects and existing repositories.

## Vision
A virtual software engineering organisation: user gives objective → platform analyses, plans, delegates to specialised agents, executes in isolated sandboxes, verifies with real tests, and delivers evidence-based reports + verified PRs.

## Two Operating Modes
- **Mode A — New Software Development:** Build from requirements → architecture → spec → code → tests → deploy.
- **Mode B — Existing Software Engineering:** Connect GitHub repo → analyse → task → patch → verify → PR.

Both share orchestration + execution infrastructure.

## Architecture (6 layers)
| Layer | Tech |
|---|---|
| Presentation | Next.js 14 + TypeScript + Monaco + WebSocket/SSE |
| API / Control Plane | FastAPI (modular monolith) |
| Intelligence | Model Router (OpenAI + Gemini adapters) |
| Orchestration | LangGraph + custom workflow runtime |
| Execution | Ephemeral sandboxes (Firecracker/gVisor-ready), Git worktrees, Playwright |
| Infrastructure | PostgreSQL (Supabase), Redis, S3-compatible storage |

## Quick Start
```bash
# Backend
cd apps/api && pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000

# Frontend
cd apps/web && npm install && npm run dev

# Infra
docker compose up -d postgres redis
```

> Optional keys: `OPENAI_API_KEY` / `GEMINI_API_KEY` switch the model router from the dev stub to real models; `GITHUB_TOKEN` enables live push + pull requests (without it, PRs are simulated and clearly labelled).

## What works today

The **Mode B (existing repository)** loop is end-to-end and real — not a mock:

```bash
# analyse + test + scan + fix + verify + open PR, in one call
curl -X POST localhost:8000/api/v1/engineering/runs \
  -H 'Content-Type: application/json' \
  -d '{"repo_url":"https://github.com/pallets/itsdangerous",
       "objective":"Harden the library and verify the test suite"}'
```

1. **Clone** into an ephemeral workspace (token injected per-command, never written to `.git/config`).
2. **Deterministic analysis** — languages, frameworks (from real import statements), dependencies, HTTP routes, entrypoints, risk signals.
3. **Isolated execution** — every command runs in a Docker container (`--network none`, memory/CPU/PID limits, read-only root, dropped capabilities) or a scrubbed subprocess jail. Secrets are never forwarded.
4. **Auto-bootstrap** — foreign repos get a throwaway `.devmind-venv`; import errors trigger one dependency-install pass (PEP 621 extras, PEP 735 `[dependency-groups]`, requirements files, npm/pnpm).
5. **Real test execution** — output parsed into passed/failed/errors with per-test messages and locations.
6. **Static security scan** — 14 rules (secrets, SQLi, command injection, weak hashing, TLS off, permissive CORS…), secrets redacted, scores + grade.
7. **Agent triage** — testing, debugging, security and code-review agents reason over that evidence, not over guesses.
8. **Verified fixes** — proposed patches are applied in a per-agent git worktree and the suite is **re-run** to prove the fix; bounded retries and cost budget.
9. **Pull request** — commit, push branch, open PR with the engineering report (live GitHub API, or clearly-marked simulation when no token).

Every run streams its timeline to the browser over SSE (`/engineering/runs/{id}/events`) — steps, agent messages, applied patches, test results and the PR link appear as they happen. Repairs are bounded and each one is re-verified; a run only reports **COMPLETED** when the suite and scanner are green at the end, otherwise **BLOCKED**.

Verified against a real repository: `pallets/itsdangerous` → 40 files analysed, **297/297 tests passing**, security 98/100, report generated, no files left dirty.

## Repo Layout
See `docs/architecture/SYSTEM_ARCHITECTURE.md` and blueprint §10.

## Mode A — generating new software

```bash
curl -X POST localhost:8000/api/v1/builds \
  -H 'Content-Type: application/json' \
  -d '{"name":"Invoice App","description":"Track invoices with login and billing",
       "features":["auth","crud","tests","docker","ci"],"publish":false}'
```

Generation is **deterministic and verified**, not free-form: the spec is turned into a real
FastAPI + Next.js project, then `compileall`, the project's own pytest suite and the security
scanner must all pass before the build is marked `COMPLETED`. Files are browsable in Build
Studio with a Monaco editor, and `publish: true` creates a private GitHub repo and pushes.

Completed builds can then be deployed: the **local** provider boots the generated API in a
short-lived process, health-checks it and streams the logs (proof it runs), while **Vercel**
stays in dry-run until `VERCEL_TOKEN` is configured. Production deployments require explicit approval.

## Key endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/builds` | Mode A: generate a project from a description |
| `POST /api/v1/deployments` | Deploy a completed build (local smoke deploy / Vercel dry-run) |
| `GET /api/v1/usage/summary` · `/usage/calls` | LLM cost, tokens, latency, fallbacks |
| `GET /api/v1/knowledge` | Search every report, decision and incident |
| `POST /api/v1/secrets` · `/secrets/rotate` | Write-only encrypted secrets with key rotation |
| `GET /api/v1/billing/usage` | Plan, spend and quota headroom (owner/admin) |
| `GET /api/v1/builds/{id}` · `/files` · `/events` | build status, generated files, live stream |
| `POST /api/v1/engineering/runs` | Start a Mode-B run (repo → analysis → fixes → PR) |
| `GET /api/v1/engineering/runs/{id}` | Poll run status, steps and full report |
| `POST /api/v1/repositories/analyse` | Clone + deterministic repository analysis |
| `POST /api/v1/testing/run` | Execute the real test suite in the sandbox |
| `POST /api/v1/security/scan` | Static scan with score, grade and findings |
| `POST /api/v1/debugging/analyse` | Parse a stack trace, find root cause |
| `GET /api/v1/github/repository` | Repo metadata, branches, live/simulation mode |
| `POST /api/v1/github/pull-requests` | Open a PR from a branch |

## Security

Authentication **fails closed**: verified Supabase JWTs (local HS256 or IdP introspection),
`exp` required, `service_role` refused, and a production deployment with no auth config
refuses every request rather than trusting callers. Every owned row is scoped to its
principal, so cross-tenant reads return 404. Requests are throttled per identity with
`Retry-After`, bodies are capped, streams are capped, and secrets are sealed with
AES-256-GCM under rotatable keys — only ciphertext and a fingerprint are stored.

See [docs/security/HARDENING.md](docs/security/HARDENING.md).

## Observability

Every model call is persisted (`provider`, `model`, `tokens`, `cost`, `latency`, fallback chain)
and correlated to the run that caused it. Dev-mode stub calls are billed at **$0.00** — no
inflated dashboards. Every build and engineering report is also captured into the Knowledge
Center and becomes searchable memory.

## Docs
- `docs/product/PRD.md` · `docs/architecture/SYSTEM_ARCHITECTURE.md` · `docs/agents/AGENT_DESIGN.md`
- `docs/database/DATABASE_SCHEMA.md` · `docs/api/API_SPECIFICATION.md` · `docs/security/SECURITY_POLICY.md`
- `docs/architecture/SANDBOX_DESIGN.md` · `docs/product/UI_DESIGN.md` · `docs/operations/TESTING_STRATEGY.md`
- `docs/deployment/DEPLOYMENT.md` · `docs/product/ROADMAP.md` · `docs/operations/RUNBOOK.md`

## Roadmap (6 months)
Phase 0 Foundations → Phase 1 Frontend → Phase 2 Backend/DB → Phase 3 AI Infra → Phase 4 Orchestrator → Phase 5 Dev Agents → Phase 6 Sandbox → Phase 7 Quality → Phase 8 GitHub/DevOps → Phase 9 Monitoring → Phase 10 Launch. See `docs/product/ROADMAP.md`.

## First Milestone (P0)
Premium dashboard + auth, project + GitHub connect, repo analysis, orchestrator + coding agent, cloud execution + testing/debugging, verified PR + engineering report.
