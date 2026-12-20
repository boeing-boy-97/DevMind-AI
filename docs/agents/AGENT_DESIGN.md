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


## Grounded agents

Agents do not guess — every run receives deterministic `context` and returns
`data` merged from real tool output:

| Agent | Deterministic input | Produces |
|---|---|---|
| Testing | executed suite: counts, failures, output tail | failure triage, reproduction |
| Debugging | parsed frames, suspect `file:line`, ±25 lines of source | root cause, minimal patch, regression test |
| Security | scanner findings (rule, severity, evidence) | triage + prioritised remediation |
| Code Review | real diff + heuristic flags | verdict (approve / request changes) |

`BaseAgent.extract_json` pulls a fenced JSON block from the reply so downstream
steps can act on structured decisions (e.g. `patches[]` are applied and then
**re-verified by re-running tests**).
