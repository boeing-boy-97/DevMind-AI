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

## Repo Layout
See `docs/architecture/SYSTEM_ARCHITECTURE.md` and blueprint §10.

## Docs
- `docs/product/PRD.md` · `docs/architecture/SYSTEM_ARCHITECTURE.md` · `docs/agents/AGENT_DESIGN.md`
- `docs/database/DATABASE_SCHEMA.md` · `docs/api/API_SPECIFICATION.md` · `docs/security/SECURITY_POLICY.md`
- `docs/architecture/SANDBOX_DESIGN.md` · `docs/product/UI_DESIGN.md` · `docs/operations/TESTING_STRATEGY.md`
- `docs/deployment/DEPLOYMENT.md` · `docs/product/ROADMAP.md` · `docs/operations/RUNBOOK.md`

## Roadmap (6 months)
Phase 0 Foundations → Phase 1 Frontend → Phase 2 Backend/DB → Phase 3 AI Infra → Phase 4 Orchestrator → Phase 5 Dev Agents → Phase 6 Sandbox → Phase 7 Quality → Phase 8 GitHub/DevOps → Phase 9 Monitoring → Phase 10 Launch. See `docs/product/ROADMAP.md`.

## First Milestone (P0)
Premium dashboard + auth, project + GitHub connect, repo analysis, orchestrator + coding agent, cloud execution + testing/debugging, verified PR + engineering report.
