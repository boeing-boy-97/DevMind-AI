"""Master Orchestrator: validate → context → analyse → plan → assign → execute → integrate → verify → repair → report.
Self-healing: max repair attempts + cost budget (never infinite loops)."""
import uuid, asyncio
from packages.contracts.schemas import AgentTask, AgentResult
from packages.workflow_engine.engine import engine
from agents.base.agent import BaseAgent
from packages.model_router.router import router
from packages.event_system.events import bus

AGENT_MAP = {
    "requirement_analyst": "Requirement Analyst", "architect": "Solution Architect",
    "task_planner": "Task Planner", "frontend": "Frontend Agent", "backend": "Backend Agent",
    "database": "Database Agent", "integration": "Integration Agent", "testing": "Testing Agent",
    "debugging": "Debugging Agent", "security": "Security Agent", "code_review": "Code Review Agent",
}
MAX_REPAIR_ATTEMPTS = 3

class Orchestrator:
    async def execute(self, project_id: str, objective: str, mode: str = "build",
                      channel: str | None = None, workflow_id: str | None = None) -> dict:
        # One identity for the workflow: the caller may supply it (so the DB row,
        # the SSE channel and telemetry all agree).
        wf_id = workflow_id or channel or f"wf_{uuid.uuid4().hex[:8]}"
        channel = channel or wf_id
        bus.publish({"channel": channel, "type": "workflow.started",
                     "workflow_id": wf_id, "objective": objective, "mode": mode})
        engine.transition("ANALYSING"); engine.transition("PLANNING"); engine.transition("RUNNING")
        plan = [
            AgentTask(task_id="t1", project_id=project_id, workflow_id=wf_id, objective=f"Analyse requirement: {objective}", acceptance_criteria=["spec produced"], allowed_tools=["read_file"]),
            AgentTask(task_id="t2", project_id=project_id, workflow_id=wf_id, objective="Design architecture", acceptance_criteria=["arch doc"], allowed_tools=["read_file"]),
            AgentTask(task_id="t3", project_id=project_id, workflow_id=wf_id, objective="Implement (frontend+backend in parallel)", acceptance_criteria=["tests pass"], allowed_tools=["read_file","write_file","run_tests"]),
            AgentTask(task_id="t4", project_id=project_id, workflow_id=wf_id, objective="Verify: run tests, security scan, review", acceptance_criteria=["evidence attached"], allowed_tools=["run_tests"]),
        ]
        for t in plan:
            t.channel = channel
        results = []
        for index, t in enumerate(plan, 1):
            bus.publish({"channel": channel, "type": "agent.started", "agent": t.task_id,
                         "objective": t.objective, "index": index, "total": len(plan)})
            agent = BaseAgent(); r = await agent.run(t)
            results.append(r.model_dump())
            bus.publish({"channel": channel, "type": "agent.message", "agent": t.task_id,
                         "status": r.status, "summary": r.summary[:400], "index": index,
                         "total": len(plan)})
        # Verification + self-healing loop
        engine.transition("VERIFYING")
        verified = all(r["status"] == "completed" for r in results)
        attempts = 0
        while not verified and attempts < MAX_REPAIR_ATTEMPTS and router.total_cost() < router.max_cost_usd:
            attempts += 1
            engine.transition("RETRY_WAIT")
            fix = await BaseAgent().run(AgentTask(task_id=f"fix{attempts}", project_id=project_id, workflow_id=wf_id, objective=f"Repair attempt {attempts}: {objective}", allowed_tools=["write_file","run_tests"], channel=channel))
            results.append(fix.model_dump())
            verified = fix.status == "completed"
            engine.transition("RUNNING")
        engine.transition("PASS" if verified else "FAILED"); engine.transition("COMPLETED" if verified else "FAILED")
        bus.publish({"channel": channel, "type": "workflow.completed" if verified else "workflow.failed",
                     "workflow_id": wf_id, "verified": verified, "cost_usd": round(router.total_cost(), 6)})
        bus.close(channel, reason="COMPLETED" if verified else "FAILED")
        return {
            "workflow_id": wf_id, "channel": channel, "status": "COMPLETED" if verified else "FAILED", "mode": mode,
            "results": results, "repair_attempts": attempts,
            "cost_usd": round(router.total_cost(), 6),
            "report": f"Engineering report: {len(results)} tasks, {attempts} repairs, verified={verified}.",
        }
orchestrator = Orchestrator()
