import asyncio, logging, os, tempfile, shutil
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import json, os, re, uuid
from app.db import (get_db, SessionLocal, Project, Workflow, AgentTask, Repository,
                    Artifact, TestRun, EngineeringRun, BuildRun, Deployment, ModelCall,
                    KnowledgeEntry, SecretRecord, audit)
from app.auth import get_current_user, require_role, tenant_id
from agents.orchestrator.orchestrator import orchestrator
from packages.repository_indexer.indexer import analyse_repo
from packages.event_system.events import bus
from packages.quality.security_scanner import scan_path
from packages.quality.test_runner import run_tests
from packages.github_client.github_client import GitHubClient, GitHubError, parse_repo_url
from agents.orchestrator.engineering import pipeline as engineering_pipeline
from agents.orchestrator.build import build_pipeline, list_project_files
from packages.deploy.base import provider_status
from packages.deploy.service import deploy_project
from packages.knowledge.store import KINDS, build_body, search, summarize_run
from agents.debugging.agent import DebuggingAgent
from packages.contracts.schemas import AgentTask as AgentTaskSchema
from packages.security.ratelimit import ConcurrencyLimiter
from packages.security.tokens import auth_mode
from packages.secrets.vault import DecryptionError, SecretVault, VaultError, VaultUnavailable

log = logging.getLogger("devmind.routes")

_SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


HEARTBEAT_S = float(os.getenv("DEVMIND_SSE_HEARTBEAT_S", "15"))
MAX_STREAMS_PER_USER = int(os.getenv("DEVMIND_MAX_STREAMS", "4"))
stream_limiter = ConcurrencyLimiter(max_per_key=MAX_STREAMS_PER_USER)


async def _sse(source, heartbeat_s: float = HEARTBEAT_S):
    """Serialise an async event stream to SSE frames.

    Emits a comment heartbeat while idle so proxies do not silently drop a quiet
    stream, and always ends with an explicit `done` frame.
    """
    agen = source.__aiter__()
    try:
        while True:
            try:
                event = await asyncio.wait_for(agen.__anext__(), timeout=heartbeat_s)
            except asyncio.TimeoutError:
                yield ": ping\n\n"
                continue
            yield f"data: {json.dumps(event, default=str)}\n\n"
    except StopAsyncIteration:
        pass
    except asyncio.CancelledError:  # client disconnected
        raise
    except Exception as exc:  # noqa: BLE001
        yield f"data: {json.dumps({'type': 'stream.error', 'detail': str(exc)})}\n\n"
    finally:
        yield "event: done\ndata: {}\n\n"


def _stream(user: dict, source):
    """Open an SSE stream, refusing to leak unbounded connections per identity."""
    identity = str(user.get("id") or "anonymous")
    if not stream_limiter.acquire(identity):
        raise HTTPException(429, "too many open streams",
                            headers={"Retry-After": "5",
                                     "X-Stream-Limit": str(MAX_STREAMS_PER_USER)})

    async def guarded():
        try:
            async for frame in _sse(source):
                yield frame
        finally:
            stream_limiter.release(identity)

    return StreamingResponse(guarded(), media_type="text/event-stream",
                             headers=_SSE_HEADERS)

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
class SecretIn(BaseModel):
    name: str; value: str
class RepoIn(BaseModel):
    project_id: str; repo_url: str; provider: str = "github"

def _p(p: Project): return {"id": p.id, "name": p.name, "status": p.status, "mode": p.mode, "description": p.description, "workspace_id": p.workspace_id}


# ---------------------------------------------------------------------------
# Tenancy: every owned row is filtered by the caller
# ---------------------------------------------------------------------------
def _strict_isolation() -> bool:
    """Strict by default whenever authentication is enforced.

    Dev/demo mode keeps legacy ownerless rows visible so existing data does not
    vanish; a real tenant never sees another tenant's rows.
    """
    flag = os.getenv("DEVMIND_STRICT_ISOLATION")
    if flag:
        return flag.strip().lower() in ("1", "true", "yes", "on")
    return auth_mode() == "enforced"


PLAN_QUOTAS = {"free": 0.0, "starter": 5.0, "pro": 25.0, "advanced": 80.0, "team": 200.0}


def _owner(user: dict) -> str:
    return str(user.get("id") or "")


def _visible(query, model, user: dict):
    owner = _owner(user)
    if _strict_isolation():
        return query.filter(model.owner_id == owner)
    return query.filter(or_(model.owner_id == owner, model.owner_id == ""))


def _get_owned(db: Session, model, row_id: str, user: dict, label: str):
    row = _visible(db.query(model).filter(model.id == row_id), model, user).first()
    if not row:
        raise HTTPException(404, f"{label} not found")
    return row


def _require_stream_access(db: Session, model, row_id: str, user: dict, label: str) -> None:
    """Streams are readable by their owner.

    A channel that was never persisted (ad-hoc/adapter streams) has no rows to leak,
    so it is allowed; anything stored in the database is ownership-checked first.
    """
    row = db.query(model).filter(model.id == row_id).first()
    if row is None:
        return
    _get_owned(db, model, row_id, user, label)


def _project_or_404(db: Session, project_id: str | None, user: dict) -> Project | None:
    if not project_id:
        return None
    return _get_owned(db, Project, project_id, user, "Project")

@router.get("/projects")
def list_projects(skip: int = 0, limit: int = 50, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = _visible(db.query(Project), Project, user).order_by(
        Project.created_at.desc()).offset(skip).limit(min(limit, 200)).all()
    return [_p(p) for p in rows]

@router.post("/projects")
def create_project(p: ProjectIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    proj = Project(name=p.name, workspace_id=p.workspace_id or tenant_id(user),
                   owner_id=_owner(user), mode=p.mode, description=p.description)
    db.add(proj); db.commit(); db.refresh(proj)
    audit(db, "project.create", user["email"], p.workspace_id)
    return _p(proj)

@router.get("/projects/{pid}")
def get_project(pid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return _p(_get_owned(db, Project, pid, user, "Project"))

@router.get("/agents")
def list_agents(user=Depends(get_current_user)): return AGENTS

@router.get("/agents/{aid}/tasks")
def agent_tasks(aid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.query(AgentTask).filter(AgentTask.agent_id == aid).all()
    return [{"id": t.id, "status": t.status, "objective": t.objective} for t in rows]

def _run_workflow(wid: str, project_id: str, objective: str, mode: str):
    """Execute a Mode-A workflow in the background, streaming events."""
    db = SessionLocal()
    try:
        wf = db.query(Workflow).filter(Workflow.id == wid).first()
        if wf:
            wf.status = "RUNNING"
            db.commit()
        result = asyncio.run(orchestrator.execute(project_id, objective, mode,
                                                  channel=wid, workflow_id=wid))
        wf = db.query(Workflow).filter(Workflow.id == wid).first()
        if wf:
            wf.status = result["status"]
            wf.state = result
        for r in result["results"]:
            db.add(AgentTask(workflow_id=wid, status=r["status"], objective=r["summary"][:500], result=r))
        db.add(Artifact(project_id=project_id, type="engineering_report",
                        content={"report": result["report"], "cost_usd": result["cost_usd"]}))
        db.commit()
        try:
            ingest_run(db, "report", {**result, "name": objective[:120]}, project_id,
                       source_id=wid)
        except Exception:  # noqa: BLE001 - capture must not fail the workflow
            log.exception("failed to ingest workflow report %s", wid)
    except Exception as exc:  # noqa: BLE001
        log.exception("workflow %s crashed", wid)
        wf = db.query(Workflow).filter(Workflow.id == wid).first()
        if wf:
            wf.status = "FAILED"
            wf.state = {"error": str(exc)}
            db.commit()
        bus.publish({"channel": wid, "type": "workflow.failed", "detail": str(exc)})
        bus.close(wid, reason="FAILED")
    finally:
        db.close()


@router.post("/workflows")
def create_workflow(w: WorkflowIn, background: BackgroundTasks, db: Session = Depends(get_db),
                    user=Depends(get_current_user)):
    _project_or_404(db, w.project_id, user)
    wid = f"wf_{uuid.uuid4().hex[:8]}"
    db.add(Workflow(id=wid, project_id=w.project_id, owner_id=_owner(user), status="QUEUED",
                    state={"objective": w.objective, "mode": w.mode}))
    db.commit()
    audit(db, "workflow.create", user["email"])
    background.add_task(_run_workflow, wid, w.project_id, w.objective, w.mode)
    return {"workflow_id": wid, "channel": wid, "status": "QUEUED", "mode": w.mode}


@router.get("/workflows/{wid}")
def get_workflow(wid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    wf = _get_owned(db, Workflow, wid, user, "Workflow")
    return {"id": wf.id, "project_id": wf.project_id, "status": wf.status, "state": wf.state}

@router.post("/workflows/{wid}/cancel")
def cancel_workflow(wid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    wf = _get_owned(db, Workflow, wid, user, "Workflow")
    wf.status = "CANCELLED"; db.commit()
    audit(db, "workflow.cancel", user["email"])
    return {"cancelled": wid}

@router.get("/workflows/{wid}/events")
async def workflow_events(wid: str, db: Session = Depends(get_db),
                          user=Depends(get_current_user)):
    """Server-sent events for a workflow: full replay, then live."""
    _require_stream_access(db, Workflow, wid, user, "Workflow")
    return _stream(user, bus.stream(wid))


@router.get("/engineering/runs/{rid}/events")
async def engineering_events(rid: str, db: Session = Depends(get_db),
                             user=Depends(get_current_user)):
    """Live agent activity for an engineering run."""
    _require_stream_access(db, EngineeringRun, rid, user, "Engineering run")
    return _stream(user, bus.stream(rid))


@router.post("/repositories/connect")
def connect_repo(r: RepoIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    proj = _project_or_404(db, r.project_id, user)
    if not proj: raise HTTPException(404, "Project not found")
    repo = Repository(project_id=r.project_id, repo_url=r.repo_url, provider=r.provider,
                      analysis={"status": "connected", "language": "detected-on-clone"})
    db.add(repo); db.commit(); db.refresh(repo)
    audit(db, "repo.connect", user["email"])
    return {"id": repo.id, "project_id": r.project_id, "repo_url": r.repo_url, "status": "connected"}

@router.get("/repositories/{rid}/analysis")
def repo_analysis(rid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    repo = db.query(Repository).filter(Repository.id == rid).first()
    if not repo:
        raise HTTPException(404, "Repository not found")
    if repo.analysis and repo.analysis.get("file_count"):
        return repo.analysis
    return {"status": "not_analysed", "repo_url": repo.repo_url,
            "hint": "POST /api/v1/repositories/analyse with this repo_url"}


class AnalyseIn(BaseModel):
    repo_url: Optional[str] = None
    path: Optional[str] = None
    project_id: Optional[str] = None
    persist: bool = True


@router.post("/repositories/analyse")
def analyse_endpoint(body: AnalyseIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Clone (if a URL is given) and deterministically analyse a repository."""
    from execution.git import gitops
    workspace = None
    try:
        if body.path and os.path.isdir(body.path):
            path = body.path
        elif body.repo_url:
            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
            workspace = gitops.clone(body.repo_url, token=token)
            path = workspace
        else:
            raise HTTPException(400, "provide repo_url or path")
        analysis = analyse_repo(path)
        if "error" in analysis:
            raise HTTPException(422, analysis["error"])
        analysis.pop("path", None)
        if body.repo_url and body.persist and body.project_id:
            repo = db.query(Repository).filter(Repository.project_id == body.project_id,
                                               Repository.repo_url == body.repo_url).first()
            if not repo:
                repo = Repository(project_id=body.project_id, repo_url=body.repo_url)
                db.add(repo)
            repo.analysis = analysis
            db.commit()
        audit(db, "repo.analyse", user["email"])
        return analysis
    except GitHubError as exc:
        raise HTTPException(502, str(exc))
    finally:
        if workspace and os.path.isdir(workspace):
            shutil.rmtree(workspace, ignore_errors=True)


class TestRunIn(BaseModel):
    project_id: Optional[str] = None
    path: Optional[str] = None
    repo_url: Optional[str] = None


@router.post("/testing/run")
def run_testing(body: TestRunIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Execute the repository's real test suite inside the sandbox."""
    from execution.git import gitops
    workspace = None
    try:
        if body.path and os.path.isdir(body.path):
            path = body.path
        elif body.repo_url:
            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
            workspace = gitops.clone(body.repo_url, token=token)
            path = workspace
        else:
            path = os.environ.get("DEVMIND_REPO_PATH", ".")
        report = run_tests(path)
        tr = TestRun(project_id=body.project_id,
                     status="passed" if report.get("ok") else "failed", report=report)
        db.add(tr); db.commit(); db.refresh(tr)
        audit(db, "testing.run", user["email"])
        return {"id": tr.id, "status": tr.status, **report}
    except GitHubError as exc:
        raise HTTPException(502, str(exc))
    finally:
        if workspace and os.path.isdir(workspace):
            shutil.rmtree(workspace, ignore_errors=True)


class DebugIn(BaseModel):
    error: str = ""
    path: Optional[str] = None


@router.post("/debugging/analyse")
async def debug_analyse(body: DebugIn, user=Depends(get_current_user)):
    """Parse a real stack trace and produce a grounded root-cause analysis."""
    agent = DebuggingAgent()
    task = AgentTaskSchema(task_id=uuid.uuid4().hex[:8], project_id="adhoc", workflow_id="debug",
                     objective="Find the root cause and propose a minimal patch",
                     allowed_tools=["read_file"])
    result = await agent.run(task, trace=body.error, path=body.path or os.environ.get("DEVMIND_REPO_PATH", "."))
    return {"status": result.status, "summary": result.summary,
            "root_cause": (result.data or {}).get("message") if isinstance(result.data, dict) else None,
            "analysis": result.data, "evidence": result.evidence}


class ScanIn(BaseModel):
    path: Optional[str] = None
    repo_url: Optional[str] = None


@router.post("/security/scan")
def security_scan(body: ScanIn, user=Depends(get_current_user)):
    from execution.git import gitops
    workspace = None
    try:
        if body.path and os.path.isdir(body.path):
            return scan_path(body.path)
        if body.repo_url:
            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
            workspace = gitops.clone(body.repo_url, token=token)
            return scan_path(workspace)
        return scan_path(os.environ.get("DEVMIND_REPO_PATH", "."))
    except GitHubError as exc:
        raise HTTPException(502, str(exc))
    finally:
        if workspace and os.path.isdir(workspace):
            shutil.rmtree(workspace, ignore_errors=True)


# --------------------------------------------------------------------------
# Engineering runs (Mode B): repo → analysis → fixes → verified PR
# --------------------------------------------------------------------------
class EngineeringIn(BaseModel):
    project_id: Optional[str] = None
    repo_url: str
    objective: str
    open_pr: bool = True


def _run_engineering(run_id: str, project_id: str, repo_url: str, objective: str, open_pr: bool):
    db = SessionLocal()
    try:
        run = db.query(EngineeringRun).filter(EngineeringRun.id == run_id).first()
        if not run:
            return
        run.status = "RUNNING"
        db.commit()
        result = asyncio.run(engineering_pipeline.run(project_id or "", repo_url, objective,
                                                     open_pr=open_pr, channel=run_id))
        run.status = result.get("status", "FAILED")
        run.report = result
        run.pr_url = (result.get("pull_request") or {}).get("url", "")
        db.commit()
        try:
            ingest_run(db, "report", result, project_id or None, source_id=run_id)
        except Exception:  # noqa: BLE001 - knowledge capture must not fail the run
            log.exception("failed to ingest engineering report %s", run_id)
    except Exception as exc:  # noqa: BLE001 - surfaced to the run record
        log.exception("engineering run %s crashed", run_id)
        run = db.query(EngineeringRun).filter(EngineeringRun.id == run_id).first()
        if run:
            run.status = "FAILED"
            run.report = {"error": str(exc)}
            db.commit()
    finally:
        db.close()


@router.post("/engineering/runs")
def create_engineering_run(body: EngineeringIn, background: BackgroundTasks,
                           db: Session = Depends(get_db), user=Depends(get_current_user)):
    _project_or_404(db, body.project_id, user)
    if not body.objective.strip():
        raise HTTPException(400, "objective is required")
    run = EngineeringRun(project_id=body.project_id, owner_id=_owner(user), repo_url=body.repo_url,
                         objective=body.objective, status="QUEUED", report={})
    db.add(run); db.commit(); db.refresh(run)
    audit(db, "engineering.run", user["email"])
    background.add_task(_run_engineering, run.id, body.project_id or "", body.repo_url, body.objective, body.open_pr)
    return {"id": run.id, "status": run.status, "repo_url": run.repo_url}


@router.get("/engineering/runs")
def list_engineering_runs(limit: int = 20, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = _visible(db.query(EngineeringRun), EngineeringRun, user).order_by(
        EngineeringRun.created_at.desc()).limit(min(limit, 200)).all()
    return [{"id": r.id, "status": r.status, "repo_url": r.repo_url, "objective": r.objective,
             "pr_url": r.pr_url, "created_at": r.created_at.isoformat() if r.created_at else None}
            for r in rows]


@router.get("/engineering/runs/{rid}")
def get_engineering_run(rid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    run = _get_owned(db, EngineeringRun, rid, user, "Engineering run")
    if not run:
        raise HTTPException(404, "Engineering run not found")
    return {"id": run.id, "status": run.status, "repo_url": run.repo_url, "objective": run.objective,
            "pr_url": run.pr_url, "report": run.report or {}}


# --------------------------------------------------------------------------
# GitHub
# --------------------------------------------------------------------------
@router.get("/github/repository")
def github_repository(repo_url: str, user=Depends(get_current_user)):
    try:
        owner, name = parse_repo_url(repo_url)
        client = GitHubClient()
        return {**client.repo_info(owner, name), "owner": owner, "name": name,
                "live": client.live, "branches": client.list_branches(owner, name)[:20]}
    except GitHubError as exc:
        raise HTTPException(400, str(exc))


class PrIn(BaseModel):
    repo_url: str
    head: str
    base: str = "main"
    title: str
    body: str = ""


@router.post("/github/pull-requests")
def github_open_pr(body: PrIn, user=Depends(get_current_user)):
    try:
        owner, name = parse_repo_url(body.repo_url)
        pr = GitHubClient().open_pull_request(owner, name, body.head, body.base, body.title, body.body)
        return pr.to_dict()
    except GitHubError as exc:
        raise HTTPException(502, str(exc))


# --------------------------------------------------------------------------
# Builds (Mode A): idea → generated project → verified → optional publish
# --------------------------------------------------------------------------
class BuildIn(BaseModel):
    name: str
    description: str = ""
    project_id: Optional[str] = None
    features: Optional[list[str]] = None
    resources: Optional[list[str]] = None
    publish: bool = False


def _run_build(build_id: str, project_id: str, name: str, description: str,
               features, resources, publish: bool):
    db = SessionLocal()
    try:
        run = db.query(BuildRun).filter(BuildRun.id == build_id).first()
        if not run:
            return
        run.status = "RUNNING"
        db.commit()
        result = build_pipeline.run(project_id, name, description, features, resources,
                                    publish=publish, channel=build_id)
        run.status = result["status"]
        run.report = result
        run.spec = result.get("spec", {})
        run.path = result.get("path", "")
        run.repo_url = (result.get("repository") or {}).get("html_url", "")
        db.commit()
        try:
            ingest_run(db, "report", result, project_id or None, source_id=build_id)
        except Exception:  # noqa: BLE001
            log.exception("failed to ingest build report %s", build_id)
    except Exception as exc:  # noqa: BLE001
        log.exception("build %s crashed", build_id)
        run = db.query(BuildRun).filter(BuildRun.id == build_id).first()
        if run:
            run.status = "FAILED"
            run.report = {"error": str(exc)}
            db.commit()
    finally:
        db.close()


@router.post("/builds")
def create_build(body: BuildIn, background: BackgroundTasks, db: Session = Depends(get_db),
                 user=Depends(get_current_user)):
    if not body.name.strip():
        raise HTTPException(400, "name is required")
    _project_or_404(db, body.project_id, user)
    run = BuildRun(project_id=body.project_id, owner_id=_owner(user), name=body.name,
                   description=body.description, status="QUEUED")
    db.add(run); db.commit(); db.refresh(run)
    audit(db, "build.create", user["email"])
    background.add_task(_run_build, run.id, body.project_id or "", body.name, body.description,
                        body.features, body.resources, body.publish)
    return {"id": run.id, "status": run.status, "name": run.name}


@router.get("/builds")
def list_builds(limit: int = 20, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = _visible(db.query(BuildRun), BuildRun, user).order_by(
        BuildRun.created_at.desc()).limit(min(limit, 200)).all()
    return [{"id": r.id, "name": r.name, "status": r.status, "repo_url": r.repo_url,
             "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]


@router.get("/builds/{bid}")
def get_build(bid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    run = _get_owned(db, BuildRun, bid, user, "Build")
    return {"id": run.id, "name": run.name, "status": run.status, "spec": run.spec,
            "path": run.path, "repo_url": run.repo_url, "report": run.report or {}}


@router.get("/builds/{bid}/events")
async def build_events(bid: str, db: Session = Depends(get_db),
                       user=Depends(get_current_user)):
    _require_stream_access(db, BuildRun, bid, user, "Build")
    return _stream(user, bus.stream(bid))


@router.get("/builds/{bid}/files")
def build_files(bid: str, path: Optional[str] = None, db: Session = Depends(get_db),
                user=Depends(get_current_user)):
    run = _get_owned(db, BuildRun, bid, user, "Build")
    files = list_project_files(run.path or "")
    if path:
        for entry in files:
            if entry["path"] == path:
                return entry
        raise HTTPException(404, "File not found")
    return {"path": run.path, "count": len(files), "files": files}


# --------------------------------------------------------------------------
# Knowledge Center
# --------------------------------------------------------------------------
def ingest_run(db: Session, kind: str, report: dict, project_id: str | None = None,
               source_id: str = "") -> KnowledgeEntry:
    """Store a run report as a searchable knowledge entry (idempotent per source)."""
    title, summary, tags = summarize_run(kind, report)
    if source_id:
        existing = db.query(KnowledgeEntry).filter(KnowledgeEntry.source_id == source_id).first()
        if existing:
            existing.title, existing.summary, existing.tags = title, summary, tags
            existing.body = build_body(title, summary, report)
            existing.content = report
            db.commit()
            return existing
    entry = KnowledgeEntry(
        project_id=project_id or None, kind=kind, title=title, summary=summary, tags=tags,
        body=build_body(title, summary, report), content=report, source_id=source_id)
    db.add(entry); db.commit(); db.refresh(entry)
    return entry


class KnowledgeIn(BaseModel):
    title: str
    summary: str = ""
    body: str = ""
    kind: str = "note"
    tags: list[str] = []
    project_id: Optional[str] = None


@router.get("/knowledge")
def list_knowledge(q: str = "", kind: Optional[str] = None, limit: int = 25,
                   db: Session = Depends(get_db), user=Depends(get_current_user)):
    query = _visible(db.query(KnowledgeEntry), KnowledgeEntry, user)
    if kind:
        query = query.filter(KnowledgeEntry.kind == kind)
    rows = query.order_by(KnowledgeEntry.created_at.desc()).limit(500).all()
    entries = [{"id": r.id, "kind": r.kind, "title": r.title, "summary": r.summary,
                "tags": r.tags or [], "project_id": r.project_id, "source_id": r.source_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "body": r.body or ""} for r in rows]
    results = search(entries, q, kind=None, limit=limit) if q else entries[:limit]
    for item in results:
        item.pop("body", None)
    return {"query": q, "count": len(results), "entries": results}


@router.get("/knowledge/stats")
def knowledge_stats(db: Session = Depends(get_db), user=Depends(get_current_user)):
    owned = _visible(db.query(KnowledgeEntry), KnowledgeEntry, user)
    rows = owned.with_entities(KnowledgeEntry.kind, func.count(KnowledgeEntry.id)).group_by(
        KnowledgeEntry.kind).all()
    total = sum(count for _, count in rows)
    return {"total": total, "by_kind": {kind: count for kind, count in rows}}


@router.get("/knowledge/{kid}")
def get_knowledge(kid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    entry = _get_owned(db, KnowledgeEntry, kid, user, "Knowledge entry")
    return {"id": entry.id, "kind": entry.kind, "title": entry.title,
            "summary": entry.summary, "tags": entry.tags or [], "content": entry.content,
            "created_at": entry.created_at.isoformat() if entry.created_at else None}


@router.post("/knowledge")
def create_knowledge(body: KnowledgeIn, db: Session = Depends(get_db),
                     user=Depends(get_current_user)):
    kind = body.kind if body.kind in KINDS else "note"
    _project_or_404(db, body.project_id, user)
    entry = KnowledgeEntry(
        project_id=body.project_id, owner_id=_owner(user), kind=kind,
        title=body.title.strip()[:200],
        summary=body.summary[:2000], tags=body.tags[:10],
        body=build_body(body.title, body.summary, body.body),
        content={"body": body.body, "author": user.get("email")})
    db.add(entry); db.commit(); db.refresh(entry)
    audit(db, "knowledge.create", user["email"])
    return {"id": entry.id, "title": entry.title, "kind": entry.kind}



# --------------------------------------------------------------------------
# Deployment posture
# --------------------------------------------------------------------------
@router.get("/system/status")
def system_status(request: Request, db: Session = Depends(get_db),
                  user=Depends(require_role("owner", "admin"))):
    """What this deployment actually enforces — not what it hopes to."""
    try:
        vault = SecretVault.from_env().info()
    except VaultUnavailable:
        vault = {"configured": False, "active_key": None, "rotation_pending": False,
                 "previous_keys": []}
    else:
        vault["configured"] = True
        vault["rotation_pending"] = bool(_visible(
            db.query(SecretRecord).filter(SecretRecord.key_id != vault["active_key"]),
            SecretRecord, user).first())
    limiter = getattr(getattr(request.app, "state", None), "rate_limiter", None)
    return {
        "auth": {"mode": auth_mode(), "strict_isolation": _strict_isolation(),
                 "role": user.get("role"), "tenant": tenant_id(user)},
        "vault": vault,
        "limits": limiter.stats() if limiter else {},
        "streams": {"max_per_identity": MAX_STREAMS_PER_USER,
                    "active": len(stream_limiter.snapshot())},
        "telemetry": {"calls": db.query(func.count(ModelCall.id)).scalar() or 0,
                      "cost_usd": round(float(db.query(
                          func.coalesce(func.sum(ModelCall.cost_usd), 0.0)).scalar() or 0.0), 6)},
    }


# --------------------------------------------------------------------------
# Secrets vault: encrypted, rotated, never readable back through the API
# --------------------------------------------------------------------------
_SECRET_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")


def _vault():
    try:
        return SecretVault.from_env()
    except VaultUnavailable as exc:
        raise HTTPException(503, "secret vault is not configured",
                            headers={"X-Vault": "unconfigured"}) from exc


def _secret_meta(row: SecretRecord) -> dict:
    return {"name": row.name, "key_id": row.key_id, "fingerprint": row.fingerprint,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None}


def get_secret_value(db: Session, name: str, owner_id: str) -> str | None:
    """Server-side secret read (agents use this; the HTTP API never exposes values)."""
    row = db.query(SecretRecord).filter(SecretRecord.name == name,
                                        SecretRecord.owner_id == owner_id).first()
    if not row:
        return None
    try:
        return _vault().open(row.name, row.key_id, row.ciphertext)
    except (VaultUnavailable, VaultError):
        return None


@router.get("/secrets")
def list_secrets(db: Session = Depends(get_db), user=Depends(get_current_user)):
    vault = _vault()
    rows = _visible(db.query(SecretRecord), SecretRecord, user).order_by(
        SecretRecord.name).all()
    stale = [row.name for row in rows if row.key_id != vault.active]
    info = vault.info()
    info["rotation_pending"] = bool(stale)
    return {"secrets": [_secret_meta(row) for row in rows], "count": len(rows),
            "vault": info, "stale": stale}


@router.post("/secrets")
def put_secret(body: "SecretIn", db: Session = Depends(get_db),
               user=Depends(get_current_user)):
    name = body.name.strip().upper()
    if not _SECRET_NAME_RE.match(name):
        raise HTTPException(400, "secret name must match ^[A-Z][A-Z0-9_]{1,63}$")
    vault = _vault()
    sealed = vault.seal(name, body.value)
    row = db.query(SecretRecord).filter(SecretRecord.name == name,
                                        SecretRecord.owner_id == _owner(user)).first()
    if row is None:
        row = SecretRecord(owner_id=_owner(user), name=name)
        db.add(row)
    row.key_id, row.ciphertext, row.fingerprint = sealed.key_id, sealed.token, sealed.fingerprint
    db.commit(); db.refresh(row)
    audit(db, "secret.write", user["email"], tenant_id(user))
    return _secret_meta(row)


@router.post("/secrets/rotate")
def rotate_secrets(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Re-seal every secret under the active key. Idempotent and safe to re-run."""
    vault = _vault()
    rows = _visible(db.query(SecretRecord), SecretRecord, user).all()
    rotated, failed = 0, []
    for row in rows:
        try:
            if row.key_id == vault.active:
                continue
            sealed = vault.reseal(row.name, row.key_id, row.ciphertext)
        except (VaultError, DecryptionError):
            failed.append(row.name)
            continue
        row.key_id, row.ciphertext, row.fingerprint = sealed.key_id, sealed.token, sealed.fingerprint
        rotated += 1
    db.commit()
    audit(db, "secret.rotate", user["email"], tenant_id(user))
    return {"rotated": rotated, "failed": failed, "active_key": vault.active,
            "remaining_stale": sum(1 for r in rows if r.key_id != vault.active)}


@router.get("/secrets/{name}")
def get_secret(name: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = _visible(db.query(SecretRecord).filter(SecretRecord.name == name.upper()),
                   SecretRecord, user).first()
    if not row:
        raise HTTPException(404, "Secret not found")
    return _secret_meta(row)


@router.delete("/secrets/{name}")
def delete_secret(name: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = _visible(db.query(SecretRecord).filter(SecretRecord.name == name.upper()),
                   SecretRecord, user).first()
    if not row:
        raise HTTPException(404, "Secret not found")
    db.delete(row); db.commit()
    audit(db, "secret.delete", user["email"], tenant_id(user))
    return {"deleted": name.upper()}


# --------------------------------------------------------------------------
# Usage / telemetry
# --------------------------------------------------------------------------
@router.get("/usage/summary")
def usage_summary(db: Session = Depends(get_db),
                  user=Depends(require_role("owner", "admin"))):
    from packages.model_router.router import router as mr

    totals = db.query(
        func.count(ModelCall.id), func.coalesce(func.sum(ModelCall.total_tokens), 0),
        func.coalesce(func.sum(ModelCall.cost_usd), 0.0),
        func.coalesce(func.avg(ModelCall.latency_ms), 0.0)).one()

    def grouped(column):
        rows = db.query(column, func.count(ModelCall.id),
                        func.coalesce(func.sum(ModelCall.total_tokens), 0),
                        func.coalesce(func.sum(ModelCall.cost_usd), 0.0),
                        func.coalesce(func.avg(ModelCall.latency_ms), 0.0)) \
            .group_by(column).all()
        return {(row[0] or "unknown"): {"calls": row[1], "tokens": int(row[2]),
                                        "cost_usd": round(float(row[3]), 6),
                                        "avg_latency_ms": round(float(row[4]))}
                for row in rows}

    fallbacks = db.query(func.count(ModelCall.id)).filter(ModelCall.status == "fallback").scalar() or 0
    free = db.query(func.count(ModelCall.id)).filter(ModelCall.provider == "stub").scalar() or 0
    return {
        "persisted": True,
        "calls": totals[0] or 0,
        "tokens": int(totals[1] or 0),
        "cost_usd": round(float(totals[2] or 0.0), 6),
        "avg_latency_ms": round(float(totals[3] or 0.0)),
        "fallbacks": fallbacks,
        "free_calls": free,
        "budget_usd": mr.max_cost_usd,
        "by_model": grouped(ModelCall.model),
        "by_provider": grouped(ModelCall.provider),
        "by_task": grouped(ModelCall.task_type),
        "live_session": mr.summary(),
    }


@router.get("/usage/calls")
def usage_calls(limit: int = Query(50, ge=1, le=200), channel: Optional[str] = None,
                db: Session = Depends(get_db), user=Depends(get_current_user)):
    query = db.query(ModelCall)
    if channel:
        query = query.filter(ModelCall.channel == channel)
    rows = query.order_by(ModelCall.created_at.desc()).limit(limit).all()
    return [{"id": r.id, "task": r.task_type, "model": r.model, "provider": r.provider,
             "tokens": r.total_tokens, "cost_usd": r.cost_usd, "latency_ms": r.latency_ms,
             "status": r.status, "agent": r.agent, "channel": r.channel,
             "at": r.created_at.isoformat() if r.created_at else None} for r in rows]


class DeployIn(BaseModel):
    build_id: str
    environment: str = "preview"
    provider: str = "local"
    approve: bool = False


@router.get("/deployments/providers")
def deployment_providers(user=Depends(get_current_user)):
    return provider_status()


@router.post("/deployments")
def create_deployment(body: DeployIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    build = _get_owned(db, BuildRun, body.build_id, user, "Build")
    if build.status != "COMPLETED":
        raise HTTPException(409, f"Build must be COMPLETED before deploying (is {build.status})")
    deployment = Deployment(build_id=build.id, owner_id=_owner(user),
                            environment=body.environment, provider=body.provider,
                            status="pending")
    db.add(deployment); db.commit(); db.refresh(deployment)
    result = deploy_project(build.path, build_name=build.name, environment=body.environment,
                            provider_name=body.provider, approve=body.approve,
                            channel=deployment.id)
    deployment.status = result["status"]
    deployment.url = result.get("url", "")
    deployment.logs = result.get("logs", [])
    deployment.report = result
    db.commit()
    audit(db, f"deploy.{body.environment}", user["email"])
    return {"id": deployment.id, **result}


@router.get("/deployments")
def list_deployments(limit: int = 20, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = _visible(db.query(Deployment), Deployment, user).order_by(
        Deployment.created_at.desc()).limit(min(limit, 200)).all()
    return [{"id": r.id, "build_id": r.build_id, "environment": r.environment,
             "provider": r.provider, "status": r.status, "url": r.url,
             "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]


@router.get("/deployments/{did}")
def get_deployment(did: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    d = _get_owned(db, Deployment, did, user, "Deployment")
    return {"id": d.id, "build_id": d.build_id, "environment": d.environment,
            "provider": d.provider, "status": d.status, "url": d.url,
            "logs": d.logs or [], "report": d.report or {}}


@router.get("/deployments/{did}/events")
async def deployment_events(did: str, db: Session = Depends(get_db),
                            user=Depends(get_current_user)):
    _require_stream_access(db, Deployment, did, user, "Deployment")
    return _stream(user, bus.stream(did))


@router.get("/artifacts/{aid}")
def artifact(aid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    a = db.query(Artifact).filter(Artifact.id == aid).first()
    if not a:
        raise HTTPException(404, "Artifact not found")
    if a.project_id:
        _get_owned(db, Project, a.project_id, user, "Artifact")
    return {"id": a.id, "type": a.type, "content": a.content}


@router.get("/billing/usage")
def billing_usage(db: Session = Depends(get_db), user=Depends(require_role("owner", "admin"))):
    """Workspace billing snapshot: persisted spend, plan and quota headroom."""
    from packages.model_router.router import router as mr
    spent = db.query(func.coalesce(func.sum(ModelCall.cost_usd), 0.0)).scalar() or 0.0
    calls = db.query(func.count(ModelCall.id)).scalar() or 0
    plan = str(user.get("plan") or "free").lower()
    quota = PLAN_QUOTAS.get(plan, PLAN_QUOTAS["free"])
    return {"plan": plan, "cost_usd": round(float(spent), 6), "calls": calls,
            "quota_usd": quota, "remaining_usd": round(max(0.0, quota - float(spent)), 6),
            "live_session": {"cost_usd": round(mr.total_cost(), 6),
                             "calls": len(mr.usage_log)}}
