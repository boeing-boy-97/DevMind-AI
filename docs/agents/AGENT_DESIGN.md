# Agent Design
## Hierarchy
User → Master Orchestrator → Planning (Requirement Analyst, Architect, Task Planner, Research) → Development (Frontend, Backend, Database, Mobile, Integration) → Quality (Testing, Debugging, Security, Performance, Code Review) → Operations (DevOps, Monitoring, Documentation, Maintenance) → Verified Deliverables.
## Contract
AgentTask{task_id,project_id,workflow_id,objective,acceptance_criteria,context_refs,allowed_tools,deadline}
AgentResult{status,summary,artifacts,evidence,errors}
## Rules
Narrow tool grants per task, token/time budgets, retry policy, structured output validation, execution logging, max repair attempts + cost budget (no infinite loops).
## Model routing
Reasoning→strong model, coding→strong coding, classification→fast/cheap, docs→cost-efficient. Router handles provider selection, fallbacks, timeouts, token limits, cost tracking, retries.
