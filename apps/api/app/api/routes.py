from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from agents.orchestrator.orchestrator import orchestrator
from packages.repository_indexer.indexer import analyse_repo
from packages.event_system.events import bus
router = APIRouter()
# In-memory store for MVP (swap with Postgres via DATABASE_URL)
projects = {}; workflows = {}; agents_list = [
    {"id":"orchestrator","name":"Master Orchestrator","role":"coordination"},
    {"id":"requirement_analyst","name":"Requirement Analyst","role":"planning"},
    {"id":"architect","name":"Solution Architect","role":"planning"},
    {"id":"frontend","name":"Frontend Agent","role":"development"},
    {"id":"backend","name":"Backend Agent","role":"development"},
    {"id":"testing","name":"Testing Agent","role":"quality"},
    {"id":"debugging","name":"Debugging Agent","role":"quality"},
    {"id":"security","name":"Security Agent","role":"quality"},
]
class ProjectIn(BaseModel):
    name: str; workspace_id: Optional[str] = "default"; mode: str = "build"; description: str = ""
class WorkflowIn(BaseModel):
    project_id: str; objective: str
class RepoIn(BaseModel):
    project_id: str; repo_url: str
@router.get("/projects")
def list_projects(): return list(projects.values())
@router.post("/projects")
def create_project(p: ProjectIn):
    import uuid; pid = str(uuid.uuid4())
    projects[pid] = {"id": pid, **p.model_dump(), "status": "active"}
    return projects[pid]
@router.get("/projects/{pid}")
def get_project(pid: str): return projects.get(pid, {"error": "not found"})
@router.get("/agents")
def list_agents(): return agents_list
@router.get("/agents/{aid}/tasks")
def agent_tasks(aid: str): return []
@router.post("/workflows")
async def create_workflow(w: WorkflowIn):
    result = await orchestrator.execute(w.project_id, w.objective)
    workflows[result["workflow_id"]] = result
    await bus.publish({"type": "workflow_completed", **result})
    return result
@router.get("/workflows/{wid}")
def get_workflow(wid: str): return workflows.get(wid, {"error": "not found"})
@router.post("/workflows/{wid}/cancel")
def cancel_workflow(wid: str): return {"cancelled": wid}
@router.get("/workflows/{wid}/events")
async def workflow_events(wid: str):
    from fastapi.responses import StreamingResponse
    import json
    async def gen():
        yield f"data: {json.dumps({'workflow_id': wid, 'status': 'streaming'})}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")
@router.post("/repositories/connect")
def connect_repo(r: RepoIn):
    return {"project_id": r.project_id, "repo_url": r.repo_url, "status": "connected", "analysis": {"language": "unknown"}}
@router.get("/repositories/{rid}/analysis")
def repo_analysis(rid: str): return analyse_repo(".")
@router.post("/testing/run")
def run_testing(body: dict): return {"status": "queued", "project_id": body.get("project_id")}
@router.post("/debugging/analyse")
def debug_analyse(body: dict): return {"status": "queued", "root_cause": "pending analysis"}
@router.post("/deployments")
def deploy(body: dict): return {"status": "prepared", "environment": body.get("environment", "staging")}
@router.get("/artifacts/{aid}")
def artifact(aid: str): return {"id": aid, "type": "report"}
