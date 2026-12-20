import os
os.environ["DATABASE_URL"] = "sqlite:///./test_devmind.db"
from apps.api.app.db import SessionLocal, Project, Base, engine
from apps.api.app.db import Project as P
def test_project_crud():
    db = SessionLocal()
    p = P(name="TestProj", mode="build")
    db.add(p); db.commit(); db.refresh(p)
    assert p.id and p.name == "TestProj"
    db.delete(p); db.commit(); db.close()
