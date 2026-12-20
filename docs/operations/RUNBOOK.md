# Runbook
## Local dev
docker compose up -d postgres redis; cd apps/api && uvicorn app.main:app --reload; cd apps/web && npm run dev
## Incident
Check /health, workflow checkpoints, sandbox logs, audit_logs. Rollback via deployments table + verified-release branch.
## Recovery
Workflows persist state; restart worker → resume from checkpoint. Never lose evidence.
