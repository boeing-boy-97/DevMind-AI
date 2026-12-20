"""Deterministic project generator.

Produces a runnable full-stack project (FastAPI backend + Next.js frontend)
from a :class:`ScaffoldSpec`. Deterministic templates beat free-form generation:
the output compiles, its tests pass, and every file is explainable.

`python -m compileall` and the generated pytest suite are part of the contract —
the build pipeline runs both before calling a project done.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from packages.scaffold.spec import ScaffoldSpec, KNOWN_FEATURES


@dataclass
class GeneratedFile:
    path: str
    content: str
    language: str = ""

    def to_dict(self) -> dict:
        return {"path": self.path, "content": self.content, "language": self.language}


def _lang(path: str) -> str:
    return {
        ".py": "python", ".tsx": "typescript", ".ts": "typescript", ".js": "javascript",
        ".json": "json", ".md": "markdown", ".yml": "yaml", ".yaml": "yaml",
        ".css": "css", ".txt": "text", ".toml": "toml", ".env": "text",
    }.get(os.path.splitext(path)[1], "text")


# --------------------------------------------------------------------------
# Backend
# --------------------------------------------------------------------------
def _backend_main(spec: ScaffoldSpec) -> str:
    auth_imports = "from .auth import current_user\n" if spec.has("auth") else ""
    auth_routes = '''
@app.post("/api/v1/auth/signup", response_model=TokenOut, status_code=201)
def signup(payload: Credentials, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(409, "email already registered")
    user = User(email=payload.email, password_hash=hash_password(payload.password))
    db.add(user); db.commit(); db.refresh(user)
    return TokenOut(access_token=issue_token(user.email), user_id=user.id)


@app.post("/api/v1/auth/login", response_model=TokenOut)
def login(payload: Credentials, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "invalid credentials")
    return TokenOut(access_token=issue_token(user.email), user_id=user.id)


@app.get("/api/v1/auth/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email}
''' if spec.has("auth") else ""

    auth_model = '''
class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
''' if spec.has("auth") else ""

    auth_schemas = '''
class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8)

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
            raise ValueError("invalid email address")
        return value.lower()


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
''' if spec.has("auth") else ""

    auth_section = '''
# ---- auth ----
import base64, hashlib, hmac, secrets

SECRET = os.environ.get("APP_SECRET", "dev-secret-change-me")


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    salt, _, digest = stored.partition("$")
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()
    return hmac.compare_digest(candidate, digest)


def issue_token(email: str) -> str:
    payload = base64.urlsafe_b64encode(email.encode()).decode().rstrip("=")
    signature = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{payload}.{signature}"


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "missing bearer token")
    token = authorization.split(" ", 1)[1]
    payload, _, signature = token.partition(".")
    expected = hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(401, "invalid token")
    email = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)).decode()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(401, "user not found")
    return user
''' if spec.has("auth") else ""

    resource_models = "\n".join(
        f'''
class {r.capitalize()}(Base):
    __tablename__ = "{r}s"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, nullable=False)
    description = Column(Text, default="")
    created_at = Column(DateTime, server_default=func.now())
'''
        for r in spec.resources
    )

    resource_schemas = "\n".join(
        f'''
class {r.capitalize()}In(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""


class {r.capitalize()}Out({r.capitalize()}In):
    id: str
    model_config = ConfigDict(from_attributes=True)
'''
        for r in spec.resources
    )

    crud_routes = "\n\n".join(
        f'''
@app.get("/api/v1/{r}s", response_model=list[{r.capitalize()}Out])
def list_{r}s(limit: int = 50, db: Session = Depends(get_db)):
    return db.query({r.capitalize()}).limit(min(limit, 200)).all()


@app.post("/api/v1/{r}s", response_model={r.capitalize()}Out, status_code=201)
def create_{r}(payload: {r.capitalize()}In, db: Session = Depends(get_db)):
    row = {r.capitalize()}(**payload.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    return row


@app.get("/api/v1/{r}s/{{item_id}}", response_model={r.capitalize()}Out)
def get_{r}(item_id: str, db: Session = Depends(get_db)):
    row = db.get({r.capitalize()}, item_id)
    if not row:
        raise HTTPException(404, "{r} not found")
    return row


@app.patch("/api/v1/{r}s/{{item_id}}", response_model={r.capitalize()}Out)
def update_{r}(item_id: str, payload: {r.capitalize()}In, db: Session = Depends(get_db)):
    row = db.get({r.capitalize()}, item_id)
    if not row:
        raise HTTPException(404, "{r} not found")
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    db.commit(); db.refresh(row)
    return row


@app.delete("/api/v1/{r}s/{{item_id}}", status_code=204)
def delete_{r}(item_id: str, db: Session = Depends(get_db)):
    row = db.get({r.capitalize()}, item_id)
    if not row:
        raise HTTPException(404, "{r} not found")
    db.delete(row); db.commit()
'''
        for r in spec.resources
    )

    return f'''"""{spec.name} — FastAPI backend (generated by DevMind AI)."""
from __future__ import annotations

import os
import re
import uuid
from datetime import datetime

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Column, DateTime, String, Text, create_engine, func
from sqlalchemy.orm import Session, declarative_base, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./{spec.package}.db")
engine = create_engine(DATABASE_URL, connect_args={{"check_same_thread": False}} if DATABASE_URL.startswith("sqlite") else {{}})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

{auth_section}
# ---- models ----
{auth_model}
{resource_models}

# ---- schemas ----
{auth_schemas}
{resource_schemas}

Base.metadata.create_all(bind=engine)

app = FastAPI(title="{spec.name}", version="0.1.0", description="{spec.description}")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {{"status": "ok", "service": "{spec.slug}", "version": "0.1.0"}}


@app.get("/api/v1/meta")
def meta():
    return {{
        "name": "{spec.name}",
        "description": "{spec.description}",
        "features": {spec.features!r},
        "resources": {[f"{r}s" for r in spec.resources]!r},
    }}

{auth_routes}
{crud_routes}
'''


def _backend_tests(spec: ScaffoldSpec) -> str:
    tests = [
        '''def test_health(client):
    assert client.get("/health").json()["status"] == "ok"''',
        '''def test_meta_lists_resources(client):
    body = client.get("/api/v1/meta").json()
    assert body["name"] and body["resources"]''',
    ]
    for r in spec.resources:
        plural = f"{r}s"
        cap = r.capitalize()
        tests.append(f'''def test_{r}_lifecycle(client):
    created = client.post("/api/v1/{plural}", json={{"name": "{cap} one", "description": "first"}})
    assert created.status_code == 201
    item_id = created.json()["id"]
    assert client.get("/api/v1/{plural}").json()[0]["name"] == "{cap} one"
    assert client.get(f"/api/v1/{plural}/{{item_id}}").json()["id"] == item_id
    updated = client.patch(f"/api/v1/{plural}/{{item_id}}", json={{"name": "{cap} two"}})
    assert updated.json()["name"] == "{cap} two"
    assert client.delete(f"/api/v1/{plural}/{{item_id}}").status_code == 204
    assert client.get(f"/api/v1/{plural}/{{item_id}}").status_code == 404''')
        tests.append(f'''def test_{r}_validation_rejects_empty_name(client):
    assert client.post("/api/v1/{plural}", json={{"name": ""}}).status_code == 422''')
    if spec.has("auth"):
        tests.append('''def test_auth_signup_login_me(client):
    signup = client.post("/api/v1/auth/signup", json={"email": "a@example.com", "password": "supersecret1"})
    assert signup.status_code == 201
    token = signup.json()["access_token"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["email"] == "a@example.com"
    login = client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "supersecret1"})
    assert login.status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "wrongpass1"}).status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401''')
        tests.append('''def test_auth_rejects_duplicate_signup(client):
    client.post("/api/v1/auth/signup", json={"email": "b@example.com", "password": "supersecret1"})
    assert client.post("/api/v1/auth/signup", json={"email": "b@example.com", "password": "supersecret1"}).status_code == 409''')
    body = "\n\n\n".join(tests)
    return f'''"""{spec.name} API tests (generated by DevMind AI)."""
import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_{spec.package}.db")

from app.main import Base, app, engine  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c


{body}
'''


# --------------------------------------------------------------------------
# Frontend
# --------------------------------------------------------------------------
def _frontend_page(spec: ScaffoldSpec) -> str:
    """React page template (plain substitution — JSX braces fight f-strings)."""
    first = spec.resources[0]
    cap = first.capitalize()
    template = """\"use client\";
import { useEffect, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type __CAP__ = { id: string; name: string; description?: string };

export default function Home() {
  const [items, setItems] = useState<__CAP__[]>([]);
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const res = await fetch(`${API}/api/v1/__PLURAL__`);
      if (!res.ok) throw new Error(await res.text());
      setItems(await res.json());
    } catch (e: any) {
      setError(e?.message ?? "API unavailable");
    }
  };

  useEffect(() => { void load(); }, []);

  const create = async () => {
    if (!name.trim()) return;
    const res = await fetch(`${API}/api/v1/__PLURAL__`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
    if (res.ok) { setName(""); await load(); }
  };

  return (
    <main style={{ maxWidth: 720, margin: "0 auto", padding: 32, fontFamily: "system-ui" }}>
      <h1>__NAME__</h1>
      <p>__DESCRIPTION__</p>
      {error && <p style={{ color: "crimson" }}>{error}</p>}
      <div style={{ display: "flex", gap: 8, margin: "16px 0" }}>
        <input value={name} onChange={(e) => setName(e.target.value)}
          placeholder="New __RESOURCE__ name" style={{ flex: 1, padding: 10 }} />
        <button onClick={create} style={{ padding: "10px 16px" }}>Add</button>
      </div>
      <ul>
        {items.map((item) => (
          <li key={item.id}>
            <strong>{item.name}</strong>{item.description ? ` — ${item.description}` : ""}
          </li>
        ))}
      </ul>
      {items.length === 0 && !error && <p>No __PLURAL__ yet.</p>}
    </main>
  );
}
"""
    return (template
            .replace("__CAP__", cap)
            .replace("__PLURAL__", f"{first}s")
            .replace("__RESOURCE__", first)
            .replace("__NAME__", spec.name)
            .replace("__DESCRIPTION__", spec.description))


def _frontend_files(spec: ScaffoldSpec) -> dict[str, str]:
    package_json = """{
  "name": "__SLUG__-web",
  "private": true,
  "scripts": { "dev": "next dev", "build": "next build", "start": "next start" },
  "dependencies": {
    "next": "14.2.35",
    "react": "^18.3.1",
    "react-dom": "^18.3.1"
  },
  "devDependencies": {
    "@types/node": "^20.14.0",
    "@types/react": "^18.3.3",
    "typescript": "^5.5.0"
  }
}
""".replace("__SLUG__", spec.slug)

    layout = """import type { Metadata } from "next";

export const metadata: Metadata = { title: "__NAME__", description: "__DESCRIPTION__" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
""".replace("__NAME__", spec.name).replace("__DESCRIPTION__", spec.description)

    return {
        "frontend/package.json": package_json,
        "frontend/next.config.js": '/** @type {import("next").NextConfig} */\n'
                                   'const nextConfig = { reactStrictMode: true };\n'
                                   'module.exports = nextConfig;\n',
        "frontend/tsconfig.json": """{
  "compilerOptions": {
    "target": "ES2020",
    "lib": ["dom", "dom.iterable", "esnext"],
    "allowJs": true,
    "skipLibCheck": true,
    "strict": true,
    "noEmit": true,
    "esModuleInterop": true,
    "module": "esnext",
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "jsx": "preserve",
    "incremental": true,
    "plugins": [{ "name": "next" }]
  },
  "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx"],
  "exclude": ["node_modules"]
}
""",
        "frontend/app/layout.tsx": layout,
        "frontend/app/page.tsx": _frontend_page(spec),
        "frontend/.env.example": "NEXT_PUBLIC_API_URL=http://localhost:8000\n",
    }


# --------------------------------------------------------------------------
# Project assembly
# --------------------------------------------------------------------------
def generate(spec: ScaffoldSpec) -> dict[str, str]:
    """Return ``{relative_path: content}`` for a complete project."""
    py = spec.package
    files: dict[str, str] = {}

    # backend
    files["backend/app/__init__.py"] = ""
    files["backend/app/main.py"] = _backend_main(spec)
    files["backend/tests/__init__.py"] = ""
    files["backend/tests/test_api.py"] = _backend_tests(spec)
    files["backend/requirements.txt"] = (
        "fastapi==0.110.0\nuvicorn[standard]==0.29.0\nSQLAlchemy==2.0.30\n"
        "pydantic==2.9.0\nhttpx==0.27.0\npytest==8.2.0\n"
    )
    files["pytest.ini"] = "[pytest]\npythonpath = backend\ntestpaths = backend/tests\naddopts = -q\n"

    # frontend
    files.update(_frontend_files(spec))

    # docs / infra
    files["README.md"] = f"""# {spec.name}

{spec.description}

Generated by **DevMind AI**.

## Features
{chr(10).join(f"- **{f}** — {KNOWN_FEATURES[f]}" for f in spec.features) or "- baseline API"}

## Backend
```bash
cd backend && pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# docs at http://localhost:8000/docs
```

## Frontend
```bash
cd frontend && npm install && npm run dev
# http://localhost:3000
```

## Tests
```bash
pytest                # backend API suite
```

## API
| Method | Path | Purpose |
|---|---|---|
{chr(10).join(f"| GET/POST | `/api/v1/{r}s` | list / create {r} |" for r in spec.resources)}
{chr(10).join(f"| GET/PATCH/DELETE | `/api/v1/{r}s/{{id}}` | {r} detail, update, delete |" for r in spec.resources)}
{"| POST | `/api/v1/auth/signup` · `/api/v1/auth/login` | authentication |" if spec.has("auth") else ""}
"""
    files[".gitignore"] = "node_modules/\n.next/\n__pycache__/\n*.db\n.env\n.venv/\ndist/\n"
    files[".env.example"] = (
        f"DATABASE_URL=sqlite:///./{py}.db\n"
        "CORS_ORIGINS=http://localhost:3000\n"
        "APP_SECRET=change-me-in-production\n"
    )

    if spec.has("docker"):
        files["backend/Dockerfile"] = """FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
"""
        files["docker-compose.yml"] = f"""services:
  api:
    build: ./backend
    ports: ["8000:8000"]
    environment:
      DATABASE_URL: sqlite:///./{py}.db
      APP_SECRET: ${{APP_SECRET:-dev-secret}}
    volumes: ["./backend:/app"]
  web:
    image: node:20-slim
    working_dir: /web
    command: sh -c "npm install && npm run dev"
    ports: ["3000:3000"]
    environment:
      NEXT_PUBLIC_API_URL: http://localhost:8000
    volumes: ["./frontend:/web"]
"""
    if spec.has("ci"):
        files[".github/workflows/ci.yml"] = """name: CI
on: [push, pull_request]
jobs:
  backend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.11" }
      - run: pip install -r backend/requirements.txt
      - run: pytest
"""
    return files


def write_project(dest: str, files: dict[str, str]) -> list[str]:
    """Materialise generated files under ``dest``; returns written paths."""
    written = []
    root = os.path.realpath(dest)
    for rel, content in files.items():
        target = os.path.realpath(os.path.join(root, rel))
        if not target.startswith(root + os.sep):
            raise ValueError(f"refusing to write outside project root: {rel}")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(content)
        written.append(rel)
    return sorted(written)


def generate_files(spec: ScaffoldSpec) -> list[GeneratedFile]:
    return [GeneratedFile(path=p, content=c, language=_lang(p)) for p, c in generate(spec).items()]
