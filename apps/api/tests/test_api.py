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
