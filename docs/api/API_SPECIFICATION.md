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
