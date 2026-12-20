from fastapi.testclient import TestClient
from app.main import app
c = TestClient(app)
def test_health(): assert c.get("/health").status_code == 200
def test_create_project():
    r = c.post("/api/v1/projects", json={"name": "Demo"})
    assert r.status_code == 200 and r.json()["name"] == "Demo"
def test_agents(): assert len(c.get("/api/v1/agents").json()) >= 5

import os


def test_security_scan_endpoint(tmp_path):
    (tmp_path / "bad.py").write_text('password = "hunter2hunter2"\n')
    r = c.post("/api/v1/security/scan", json={"path": str(tmp_path)})
    assert r.status_code == 200
    body = r.json()
    assert body["score"] < 100 and body["counts"]["high"] >= 1


def test_analyse_local_path(tmp_path):
    (tmp_path / "main.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n")
    r = c.post("/api/v1/repositories/analyse", json={"path": str(tmp_path), "persist": False})
    assert r.status_code == 200
    assert r.json()["primary_language"] == "Python"


def test_engineering_runs_listing():
    r = c.get("/api/v1/engineering/runs")
    assert r.status_code == 200 and isinstance(r.json(), list)


def test_engineering_run_requires_objective():
    r = c.post("/api/v1/engineering/runs", json={"repo_url": "o/r", "objective": "  "})
    assert r.status_code == 400


def test_engineering_run_unknown_id():
    assert c.get("/api/v1/engineering/runs/does-not-exist").status_code == 404


def test_github_rejects_bad_url():
    assert c.get("/api/v1/github/repository", params={"repo_url": "not-a-repo"}).status_code == 400


def test_engineering_events_stream_replays_finished_run():
    from packages.event_system.events import bus, event

    bus.reset()
    bus.publish(event("run-test", "step", name="clone", status="ok"))
    bus.publish(event("run-test", "run.completed", status="COMPLETED"))
    with c.stream("GET", "/api/v1/engineering/runs/run-test/events") as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())
    assert "run.completed" in body and "clone" in body


def test_workflow_lifecycle_is_async_and_streams():
    project = c.post("/api/v1/projects", json={"name": "Stream"}).json()
    created = c.post("/api/v1/workflows", json={"project_id": project["id"],
                                                "objective": "demo build"}).json()
    assert created["status"] == "QUEUED" and created["workflow_id"].startswith("wf_")
    wid = created["workflow_id"]
    for _ in range(60):
        status = c.get(f"/api/v1/workflows/{wid}").json()["status"]
        if status not in ("QUEUED", "RUNNING", "CREATED"):
            break
        import time as _t
        _t.sleep(0.1)
    # Must genuinely complete — a validation error would previously masquerade as FAILED.
    assert status == "COMPLETED"
    state = c.get(f"/api/v1/workflows/{wid}").json()["state"]
    assert len(state["results"]) == 4
    assert state["report"].startswith("Engineering report")
    with c.stream("GET", f"/api/v1/workflows/{wid}/events") as response:
        body = "".join(response.iter_text())
    assert "workflow.completed" in body or "workflow.failed" in body


def test_build_lifecycle_generates_project():
    import time as _t

    created = c.post("/api/v1/builds", json={
        "name": "API Build Demo",
        "description": "Track tasks with login",
        "features": ["crud", "tests"],
        "resources": ["task"],
    }).json()
    assert created["status"] == "QUEUED"
    bid = created["id"]

    for _ in range(120):
        build = c.get(f"/api/v1/builds/{bid}").json()
        if build["status"] not in ("QUEUED", "RUNNING"):
            break
        _t.sleep(0.2)

    assert build["status"] == "COMPLETED", build.get("report", {}).get("errors")
    report = build["report"]
    assert report["verification"]["tests"]["passed"] > 0
    assert report["verification"]["tests"]["failed"] == 0

    files = c.get(f"/api/v1/builds/{bid}/files").json()
    paths = {f["path"] for f in files["files"]}
    assert "backend/app/main.py" in paths and "README.md" in paths

    single = c.get(f"/api/v1/builds/{bid}/files", params={"path": "backend/app/main.py"}).json()
    assert "FastAPI" in single["content"]

    assert c.get(f"/api/v1/builds/{bid}/files", params={"path": "nope.py"}).status_code == 404
    assert c.get("/api/v1/builds/does-not-exist").status_code == 404
    assert c.post("/api/v1/builds", json={"name": "  "}).status_code == 400


def _completed_build(name="Deployable App"):
    import time as _t
    created = c.post("/api/v1/builds", json={"name": name, "description": "demo",
                                             "features": ["crud", "tests"],
                                             "resources": ["task"]}).json()
    for _ in range(120):
        build = c.get(f"/api/v1/builds/{created['id']}").json()
        if build["status"] not in ("QUEUED", "RUNNING"):
            return build
        _t.sleep(0.2)
    return build


def test_deployment_providers_endpoint():
    providers = c.get("/api/v1/deployments/providers").json()
    assert providers["local"]["available"] is True
    assert "vercel" in providers


def test_local_deploy_of_completed_build():
    build = _completed_build("Deployable App")
    assert build["status"] == "COMPLETED"
    result = c.post("/api/v1/deployments", json={
        "build_id": build["id"], "environment": "preview", "provider": "local"}).json()
    assert result["status"] == "deployed", result.get("detail")
    assert result["url"].startswith("http://127.0.0.1:")
    assert any("health:" in line for line in result["logs"])

    fetched = c.get(f"/api/v1/deployments/{result['id']}").json()
    assert fetched["status"] == "deployed" and fetched["logs"]
    assert any(d["id"] == result["id"] for d in c.get("/api/v1/deployments").json())


def test_production_deploy_requires_approval():
    build = _completed_build("Prod App")
    blocked = c.post("/api/v1/deployments", json={
        "build_id": build["id"], "environment": "production", "provider": "local"}).json()
    assert blocked["status"] == "blocked" and blocked["approval_required"] is True

    approved = c.post("/api/v1/deployments", json={
        "build_id": build["id"], "environment": "production", "provider": "local",
        "approve": True}).json()
    assert approved["status"] == "deployed"


def test_deploy_requires_completed_build_and_exists():
    assert c.post("/api/v1/deployments", json={"build_id": "missing"}).status_code == 404
    assert c.get("/api/v1/deployments/missing").status_code == 404


def test_telemetry_captures_workflow_calls():
    import time as _t
    project = c.post("/api/v1/projects", json={"name": "Telemetry"}).json()
    created = c.post("/api/v1/workflows", json={"project_id": project["id"],
                                                "objective": "measure me"}).json()
    for _ in range(60):
        if c.get(f"/api/v1/workflows/{created['workflow_id']}").json()["status"] == "COMPLETED":
            break
        _t.sleep(0.1)

    summary = c.get("/api/v1/usage/summary").json()
    assert summary["calls"] >= 4
    assert summary["by_provider"]["stub"]["calls"] >= 4
    assert summary["cost_usd"] == 0.0          # stub work must never be billed
    assert summary["free_calls"] >= 4

    calls = c.get("/api/v1/usage/calls", params={"limit": 10}).json()
    assert calls and all({"model", "provider", "tokens", "latency_ms"} <= set(x) for x in calls)

    scoped = c.get("/api/v1/usage/calls", params={"channel": created["workflow_id"]}).json()
    assert scoped and all(x["channel"] == created["workflow_id"] for x in scoped)


def test_knowledge_capture_and_search():
    import time as _t
    build = c.post("/api/v1/builds", json={"name": "Knowledge Build", "description": "capture me",
                                          "features": ["crud"], "resources": ["note"]}).json()
    for _ in range(120):
        if c.get(f"/api/v1/builds/{build['id']}").json()["status"] not in ("QUEUED", "RUNNING"):
            break
        _t.sleep(0.2)

    stats = c.get("/api/v1/knowledge/stats").json()
    assert stats["total"] >= 1 and stats["by_kind"].get("report", 0) >= 1

    found = c.get("/api/v1/knowledge", params={"q": "Knowledge Build"}).json()
    assert found["count"] >= 1
    entry_id = found["entries"][0]["id"]

    detail = c.get(f"/api/v1/knowledge/{entry_id}").json()
    assert detail["title"] and detail["kind"] == "report"

    note = c.post("/api/v1/knowledge", json={"title": "We chose SQLite for dev",
                                            "summary": "faster iteration",
                                            "body": "Postgres in prod"}).json()
    assert note["kind"] == "note"
    assert c.get("/api/v1/knowledge", params={"q": "sqlite iteration"}).json()["count"] >= 1


def test_knowledge_404():
    assert c.get("/api/v1/knowledge/missing-id").status_code == 404
