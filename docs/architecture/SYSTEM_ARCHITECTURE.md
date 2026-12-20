# System Architecture
## Layers
Client (Next.js/Monaco/WS) → Control Plane (FastAPI/Auth/Policy) → Orchestration (LangGraph/Task Graph) → Model Router (OpenAI/Gemini) → Workers → Events (Redis) → Execution Plane (Sandbox/Git/Browser/Test) → PostgreSQL/Object Storage/GitHub/Observability.
## Principles
- Frontend never calls models directly; all via backend.
- API never executes untrusted code; sandbox only.
- Agents never touch prod DB directly.
- Modular monolith first; split when justified.
- Every state transition persisted; workflows survive worker restart.
## Folder rules
apps/web: no agent reasoning. apps/api: no untrusted exec. agents: no prod DB. packages/contracts: shared schemas. execution: sandbox perms. infrastructure: reproducible deploys.
