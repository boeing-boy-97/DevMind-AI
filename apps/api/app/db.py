"""Database layer: SQLAlchemy models, Postgres (Supabase) with SQLite fallback for dev/tests."""
import os, uuid
from sqlalchemy import (create_engine, Column, String, Text, JSON, DateTime,
                        ForeignKey, Integer, Float)
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.sql import func

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./devmind.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

def _uuid(): return str(uuid.uuid4())

class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=_uuid)
    email = Column(String, unique=True, nullable=False)
    name = Column(String, default="")
    created_at = Column(DateTime, server_default=func.now())

class Workspace(Base):
    __tablename__ = "workspaces"
    id = Column(String, primary_key=True, default=_uuid)
    owner_id = Column(String, ForeignKey("users.id"), nullable=True)
    name = Column(String, nullable=False)
    plan = Column(String, default="free")

class Project(Base):
    __tablename__ = "projects"
    id = Column(String, primary_key=True, default=_uuid)
    workspace_id = Column(String, ForeignKey("workspaces.id"), nullable=True)
    owner_id = Column(String, default="", index=True)
    name = Column(String, nullable=False)
    status = Column(String, default="active")
    mode = Column(String, default="build")  # build | engineer
    description = Column(Text, default="")
    created_at = Column(DateTime, server_default=func.now())

class Repository(Base):
    __tablename__ = "repositories"
    id = Column(String, primary_key=True, default=_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=False)
    provider = Column(String, default="github")
    repo_url = Column(String, default="")
    analysis = Column(JSON, default=dict)

class Workflow(Base):
    __tablename__ = "workflows"
    id = Column(String, primary_key=True, default=_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=False)
    owner_id = Column(String, default="", index=True)
    status = Column(String, default="CREATED")
    state = Column(JSON, default=dict)
    created_at = Column(DateTime, server_default=func.now())

class AgentTask(Base):
    __tablename__ = "agent_tasks"
    id = Column(String, primary_key=True, default=_uuid)
    workflow_id = Column(String, ForeignKey("workflows.id"), nullable=False)
    agent_id = Column(String, nullable=True)
    status = Column(String, default="QUEUED")
    objective = Column(Text, default="")
    acceptance_criteria = Column(JSON, default=list)
    result = Column(JSON, default=dict)

class Artifact(Base):
    __tablename__ = "artifacts"
    id = Column(String, primary_key=True, default=_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=True)
    type = Column(String, default="report")
    storage_path = Column(String, default="")
    content = Column(JSON, default=dict)

class TestRun(Base):
    __tablename__ = "test_runs"
    id = Column(String, primary_key=True, default=_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=True)
    status = Column(String, default="queued")
    report = Column(JSON, default=dict)

class EngineeringRun(Base):
    """A Mode-B run: existing repository → analysis → fixes → verified PR."""
    __tablename__ = "engineering_runs"
    id = Column(String, primary_key=True, default=_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=True)
    owner_id = Column(String, default="", index=True)
    repo_url = Column(String, default="")
    objective = Column(Text, default="")
    status = Column(String, default="QUEUED")  # QUEUED|RUNNING|COMPLETED|BLOCKED|FAILED
    report = Column(JSON, default=dict)
    pr_url = Column(String, default="")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class BuildRun(Base):
    """A Mode-A run: generate a new project from scratch and verify it."""
    __tablename__ = "build_runs"
    id = Column(String, primary_key=True, default=_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=True)
    owner_id = Column(String, default="", index=True)
    name = Column(String, default="")
    description = Column(Text, default="")
    status = Column(String, default="QUEUED")  # QUEUED|RUNNING|COMPLETED|BLOCKED|FAILED
    path = Column(String, default="")
    spec = Column(JSON, default=dict)
    report = Column(JSON, default=dict)
    repo_url = Column(String, default="")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class Deployment(Base):
    """A deployment attempt for a generated build."""
    __tablename__ = "deployments"
    id = Column(String, primary_key=True, default=_uuid)
    build_id = Column(String, ForeignKey("build_runs.id"), nullable=True)
    owner_id = Column(String, default="", index=True)
    environment = Column(String, default="preview")
    provider = Column(String, default="local")
    status = Column(String, default="pending")  # deployed|failed|blocked|dry_run
    url = Column(String, default="")
    logs = Column(JSON, default=list)
    report = Column(JSON, default=dict)
    created_at = Column(DateTime, server_default=func.now())


class ModelCall(Base):
    """One LLM call — the unit of telemetry for cost, latency and fallbacks."""
    __tablename__ = "model_calls"
    id = Column(String, primary_key=True)
    created_at = Column(DateTime, server_default=func.now(), index=True)
    task_type = Column(String, default="", index=True)
    model = Column(String, default="")
    provider = Column(String, default="", index=True)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    cost_usd = Column(Float, default=0.0)
    latency_ms = Column(Integer, default=0)
    status = Column(String, default="ok")
    channel = Column(String, default="")
    workflow_id = Column(String, default="")
    agent = Column(String, default="")
    detail = Column(JSON, default=dict)


class KnowledgeEntry(Base):
    """A searchable engineering artifact: report, decision or note."""
    __tablename__ = "knowledge_entries"
    id = Column(String, primary_key=True, default=_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=True, index=True)
    owner_id = Column(String, default="", index=True)
    kind = Column(String, default="report", index=True)
    title = Column(String, default="")
    summary = Column(Text, default="")
    body = Column(Text, default="")
    tags = Column(JSON, default=list)
    content = Column(JSON, default=dict)
    source_id = Column(String, default="")
    created_at = Column(DateTime, server_default=func.now(), index=True)


class SecretRecord(Base):
    """An encrypted secret. The value is never stored — only ciphertext + key id."""
    __tablename__ = "secrets"
    id = Column(String, primary_key=True, default=_uuid)
    owner_id = Column(String, default="", index=True)
    name = Column(String, default="", index=True)
    key_id = Column(String, default="")
    ciphertext = Column(Text, default="")
    fingerprint = Column(String, default="")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(String, primary_key=True, default=_uuid)
    workspace_id = Column(String, nullable=True)
    actor = Column(String, default="system")
    action = Column(String, default="")
    created_at = Column(DateTime, server_default=func.now())

Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

def ensure_columns():
    """Additive migration for existing dev databases (SQLite/Postgres).

    `create_all` never alters an existing table, so new tenancy columns would be
    missing on a database created before this phase. Adding a nullable column is
    safe and idempotent.
    """
    from sqlalchemy import inspect, text
    inspector = inspect(engine)
    wanted = {"projects": "owner_id", "workflows": "owner_id", "build_runs": "owner_id",
              "engineering_runs": "owner_id", "knowledge_entries": "owner_id",
              "deployments": "owner_id"}
    with engine.begin() as conn:
        for table, column in wanted.items():
            if not inspector.has_table(table):
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            if column not in existing:
                conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {column} VARCHAR DEFAULT \'\''))

def audit(db, action: str, actor: str = "system", workspace_id: str = None):
    db.add(AuditLog(action=action, actor=actor, workspace_id=workspace_id))
    db.commit()
