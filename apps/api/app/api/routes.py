from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import json, uuid
from app.db import get_db, Project, Workflow, AgentTask, Repository, Artifact, TestRun, audit
from app.auth import get_current_user
from agents.orchestrator.orchestrator import orchestrator
from packages.repository_indexer.indexer import analyse_repo
from packages.event_system.events import bus

router = APIRouter()
AGENTS = [
    {"id":"orchestrator","name":"Master Orchestrator","role":"coordination"},
    {"id":"requirement_analyst","name":"Requirement Analyst","role":"planning"},
    {"id":"architect","name":"Solution Architect","role":"planning"},
    {"id":"task_planner","name":"Task Planner","role":"planning"},
    {"id":"frontend","name":"Frontend Agent","role":"development"},
    {"id":"backend","name":"Backend Agent","role":"development"},
    {"id":"database","name":"Database Agent","role":"development"},
    {"id":"integration","name":"Integration Agent","role":"development"},
    {"id":"testing","name":"Testing Agent","role":"quality"},
    {"id":"debugging","name":"Debugging Agent","role":"quality"},
    {"id":"security","name":"Security Agent","role":"quality"},
    {"id":"code_review","name":"Code Review Agent","role":"quality"},
    {"id":"devops","name":"DevOps Agent","role":"operations"},
]

class ProjectIn(BaseModel):
    name: str; workspace_id: Optional[str] = None; mode: str = "build"; description: str = ""
class WorkflowIn(BaseModel):
    project_id: str; objective: str; mode: str = "build"
class RepoIn(BaseModel):
    project_id: str; repo_url: str; provider: str = "github"

def _p(p: Project): return {"id": p.id, "name": p.name, "status": p.status, "mode": p.mode, "description": p.description, "workspace_id": p.workspace_id}

@router.get("/projects")
def list_projects(skip: int = 0, limit: int = 50, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.query(Project).offset(skip).limit(limit).all()
    return [_p(p) for p in rows]

@router.post("/projects")
def create_project(p: ProjectIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    proj = Project(name=p.name, workspace_id=p.workspace_id, mode=p.mode, description=p.description)
    db.add(proj); db.commit(); db.refresh(proj)
    audit(db, "project.create", user["email"], p.workspace_id)
    return _p(proj)

@router.get("/projects/{pid}")
def get_project(pid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    p = db.query(Project).filter(Project.id == pid).first()
    if not p: raise HTTPException(404, "Project not found")
    return _p(p)

@router.get("/agents")
def list_agents(user=Depends(get_current_user)): return AGENTS

@router.get("/agents/{aid}/tasks")
def agent_tasks(aid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.query(AgentTask).filter(AgentTask.agent_id == aid).all()
    return [{"id": t.id, "status": t.status, "objective": t.objective} for t in rows]

@router.post("/workflows")
async def create_workflow(w: WorkflowIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    proj = db.query(Project).filter(Project.id == w.project_id).first()
    if not proj: raise HTTPException(404, "Project not found")
    result = await orchestrator.execute(w.project_id, w.objective, w.mode)
    wf = Workflow(id=result["workflow_id"], project_id=w.project_id, status=result["status"], state=result)
    db.add(wf)
    for r in result["results"]:
        db.add(AgentTask(workflow_id=result["workflow_id"], status=r["status"], objective=r["summary"][:500], result=r))
    db.add(Artifact(project_id=w.project_id, type="engineering_report", content={"report": result["report"], "cost_usd": result["cost_usd"]}))
    db.commit()
    audit(db, "workflow.create", user["email"])
    await bus.publish({"type": "workflow_completed", **result})
    return result

@router.get("/workflows/{wid}")
def get_workflow(wid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    wf = db.query(Workflow).filter(Workflow.id == wid).first()
    if not wf: raise HTTPException(404, "Workflow not found")
    return {"id": wf.id, "project_id": wf.project_id, "status": wf.status, "state": wf.state}

@router.post("/workflows/{wid}/cancel")
def cancel_workflow(wid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    wf = db.query(Workflow).filter(Workflow.id == wid).first()
    if wf: wf.status = "CANCELLED"; db.commit()
    audit(db, "workflow.cancel", user["email"])
    return {"cancelled": wid}

@router.get("/workflows/{wid}/events")
async def workflow_events(wid: str, user=Depends(get_current_user)):
    async def gen():
        yield f"data: {json.dumps({'workflow_id': wid, 'status': 'streaming'})}\n\n"
        yield f"data: {json.dumps({'workflow_id': wid, 'status': 'completed'})}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")

@router.post("/repositories/connect")
def connect_repo(r: RepoIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    proj = db.query(Project).filter(Project.id == r.project_id).first()
    if not proj: raise HTTPException(404, "Project not found")
    repo = Repository(project_id=r.project_id, repo_url=r.repo_url, provider=r.provider,
                      analysis={"status": "connected", "language": "detected-on-clone"})
    db.add(repo); db.commit(); db.refresh(repo)
    audit(db, "repo.connect", user["email"])
    return {"id": repo.id, "project_id": r.project_id, "repo_url": r.repo_url, "status": "connected"}

@router.get("/repositories/{rid}/analysis")
def repo_analysis(rid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return analyse_repo(".")

@router.post("/testing/run")
def run_testing(body: dict, db: Session = Depends(get_db), user=Depends(get_current_user)):
    tr = TestRun(project_id=body.get("project_id"), status="queued", report={"suite": body.get("suite", "unit")})
    db.add(tr); db.commit(); db.refresh(tr)
    return {"id": tr.id, "status": "queued"}

@router.post("/debugging/analyse")
def debug_analyse(body: dict, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return {"status": "queued", "root_cause": "pending analysis", "error": body.get("error", "")[:200]}

@router.post("/deployments")
def deploy(body: dict, db: Session = Depends(get_db), user=Depends(get_current_user)):
    audit(db, "deploy.prepare", user["email"])
    return {"status": "prepared", "environment": body.get("environment", "staging"), "requires_approval": body.get("environment") == "production"}

@router.get("/artifacts/{aid}")
def artifact(aid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    a = db.query(Artifact).filter(Artifact.id == aid).first()
    if not a: raise HTTPException(404, "Artifact not found")
    return {"id": a.id, "type": a.type, "content": a.content}

@router.get("/billing/usage")
def billing_usage(user=Depends(get_current_user)):
    from packages.model_router.router import router as mr
    return {"cost_usd": round(mr.total_cost(), 6), "calls": len(mr.usage_log), "plan": "free"}
