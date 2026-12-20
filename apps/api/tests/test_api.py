from fastapi.testclient import TestClient
from app.main import app
c = TestClient(app)
def test_health(): assert c.get("/health").status_code == 200
def test_create_project():
    r = c.post("/api/v1/projects", json={"name": "Demo"})
    assert r.status_code == 200 and r.json()["name"] == "Demo"
def test_agents(): assert len(c.get("/api/v1/agents").json()) >= 5
