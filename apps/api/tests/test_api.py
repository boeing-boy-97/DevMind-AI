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
