# Testing Strategy
Pyramid: E2E (Playwright) → Integration (API/DB/Agents) → Unit (Vitest/Pytest).
Layers: Frontend Vitest+RTL, Backend Pytest, API HTTPX, Browser Playwright, DB Postgres test env, Security Semgrep/Trivy, Perf k6, Agent eval datasets, Workflow deterministic tests.
Agent eval: completion accuracy, tool selection, invalid-call rate, cost/success, time, regression, retries, evidence quality. Promote to prod only after passing eval suite.
Release gates: critical tests pass, no critical vulns, migrations tested, auth/isolation verified, no secret leaks, rollback tested, restart recovery.
