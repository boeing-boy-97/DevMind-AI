"""Phase 9: auth enforcement, tenancy, rate limits, body caps and the secret vault."""
import secrets as pysecrets
import time

import pytest
from fastapi.testclient import TestClient

from app.auth import get_current_user
from app.db import SecretRecord, SessionLocal
from app.main import app
from packages.security.ratelimit import Rule
from packages.secrets.vault import generate_key

c = TestClient(app)

# A fresh signing key per run: tests must never ship a literal credential.
SIGNING_KEY = "unit-" + pysecrets.token_hex(16)


@pytest.fixture(autouse=True)
def _reset_limiter():
    app.state.rate_limiter.reset()
    yield
    app.state.rate_limiter.reset()
    app.dependency_overrides.clear()


def _as(user_id: str, role: str = "owner"):
    app.dependency_overrides[get_current_user] = lambda: {
        "id": user_id, "email": f"{user_id}@example.com", "role": role,
        "workspace_id": f"ws_{user_id}", "plan": "pro"}


# -- transport hardening ----------------------------------------------------
def test_security_headers_on_every_response():
    r = c.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["content-security-policy"].startswith("default-src 'none'")
    assert c.get("/api/v1/agents").headers["cache-control"] == "no-store"


def test_oversized_body_is_rejected_early():
    big = "x" * (1024 * 1024 + 10)
    r = c.post("/api/v1/projects", json={"name": big})
    assert r.status_code == 413
    assert r.json()["code"] == "body_too_large"


def test_rate_limit_returns_429_with_retry_after():
    app.state.rate_limiter.set_rule("read", Rule(limit=2, window_s=60, burst=2))
    assert c.get("/api/v1/agents").status_code == 200
    second = c.get("/api/v1/agents")
    assert second.status_code == 200
    assert second.headers["X-RateLimit-Remaining"] == "0"
    blocked = c.get("/api/v1/agents")
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"
    assert int(blocked.headers["Retry-After"]) >= 1
    app.state.rate_limiter.reset()
    app.state.rate_limiter.set_rule("read", Rule(limit=1200, window_s=60, burst=240))
    assert c.get("/api/v1/agents").status_code == 200


def test_health_is_never_rate_limited():
    app.state.rate_limiter.set_rule("read", Rule(limit=1, window_s=60, burst=1))
    for _ in range(5):
        assert c.get("/health").status_code == 200
    app.state.rate_limiter.reset()
    app.state.rate_limiter.set_rule("read", Rule(limit=1200, window_s=60, burst=240))


# -- authentication ---------------------------------------------------------
def test_missing_token_is_401_when_auth_is_enforced(monkeypatch):
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SIGNING_KEY)
    assert c.get("/api/v1/projects").status_code == 401


def test_valid_token_is_accepted_and_bad_tokens_are_not(monkeypatch):
    from packages.security.tokens import Principal, demo_token
    secret = SIGNING_KEY
    monkeypatch.setenv("SUPABASE_JWT_SECRET", secret)

    token = demo_token(Principal(id="u-ok", email="ok@example.com"), secret)
    r = c.get("/api/v1/projects", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200

    expired = demo_token(Principal(id="u-old", email="old@example.com"), secret)
    from jose import jwt
    expired = jwt.encode({"sub": "u-old", "exp": int(time.time()) - 10}, secret,
                         algorithm="HS256")
    assert c.get("/api/v1/projects",
                 headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    forged = demo_token(Principal(id="u-x", email="x@example.com"), "wrong-secret")
    assert c.get("/api/v1/projects",
                 headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_service_role_token_cannot_pose_as_a_user(monkeypatch):
    from jose import jwt
    secret = SIGNING_KEY
    monkeypatch.setenv("SUPABASE_JWT_SECRET", secret)
    token = jwt.encode({"sub": "svc", "role": "service_role",
                        "exp": int(time.time()) + 600}, secret, algorithm="HS256")
    assert c.get("/api/v1/projects",
                 headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_production_without_auth_config_refuses_everything(monkeypatch):
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.setenv("DEVMIND_ENV", "production")
    assert c.get("/api/v1/projects").status_code == 503


# -- tenancy ----------------------------------------------------------------
def test_tenants_cannot_read_each_others_resources(monkeypatch):
    monkeypatch.setenv("DEVMIND_STRICT_ISOLATION", "1")

    _as("user-a")
    project = c.post("/api/v1/projects", json={"name": "A private"}).json()
    build = c.post("/api/v1/builds", json={"name": "A build", "project_id": project["id"]}).json()
    note = c.post("/api/v1/knowledge", json={"title": "A secret note"}).json()

    _as("user-b")
    assert project["id"] not in [p["id"] for p in c.get("/api/v1/projects").json()]
    assert c.get(f"/api/v1/projects/{project['id']}").status_code == 404
    assert c.get(f"/api/v1/builds/{build['id']}").status_code == 404
    assert c.get(f"/api/v1/knowledge/{note['id']}").status_code == 404
    assert all(row["id"] != build["id"] for row in c.get("/api/v1/builds").json())
    # Creating inside someone else's project is refused, not silently allowed.
    assert c.post("/api/v1/builds", json={"name": "intruder",
                                          "project_id": project["id"]}).status_code == 404

    _as("user-a")
    assert c.get(f"/api/v1/projects/{project['id']}").status_code == 200
    assert c.get(f"/api/v1/knowledge/{note['id']}").status_code == 200


def test_non_admin_cannot_read_workspace_billing():
    _as("user-member", role="member")
    assert c.get("/api/v1/usage/summary").status_code == 403
    assert c.get("/api/v1/billing/usage").status_code == 403


# -- secrets vault ----------------------------------------------------------
@pytest.fixture
def vault_env(monkeypatch):
    k1 = generate_key()
    monkeypatch.setenv("DEVMIND_KEK_V1", k1)
    monkeypatch.setenv("DEVMIND_KEK_ACTIVE", "V1")
    monkeypatch.delenv("DEVMIND_KEK_V2", raising=False)
    return k1


def test_secrets_are_write_only(vault_env):
    _as("user-secrets")
    created = c.post("/api/v1/secrets", json={"name": "github_token",
                                             "value": "ghp_topsecret"}).json()
    assert created["name"] == "GITHUB_TOKEN" and created["key_id"] == "V1"
    assert created["fingerprint"].startswith("fp_")
    assert "ghp_topsecret" not in str(created)

    listing = c.get("/api/v1/secrets").json()
    assert listing["count"] == 1 and "ghp_topsecret" not in str(listing)
    detail = c.get("/api/v1/secrets/GITHUB_TOKEN").json()
    assert "ghp_topsecret" not in str(detail)

    with SessionLocal() as db:
        row = db.query(SecretRecord).filter(SecretRecord.name == "GITHUB_TOKEN").first()
    assert "ghp_topsecret" not in row.ciphertext

    assert c.post("/api/v1/secrets", json={"name": "bad name", "value": "x"}).status_code == 400
    assert c.delete("/api/v1/secrets/GITHUB_TOKEN").json()["deleted"] == "GITHUB_TOKEN"
    assert c.get("/api/v1/secrets/GITHUB_TOKEN").status_code == 404


def test_secret_rotation_moves_rows_to_the_new_key(vault_env, monkeypatch):
    _as("user-rotate")
    c.post("/api/v1/secrets", json={"name": "STRIPE_KEY", "value": "sk_live_123"})
    assert c.get("/api/v1/secrets").json()["stale"] == []

    monkeypatch.setenv("DEVMIND_KEK_V2", generate_key())
    monkeypatch.setenv("DEVMIND_KEK_ACTIVE", "V2")
    assert c.get("/api/v1/secrets").json()["stale"] == ["STRIPE_KEY"]

    result = c.post("/api/v1/secrets/rotate").json()
    assert result["rotated"] == 1 and result["failed"] == [] and result["active_key"] == "V2"
    assert c.get("/api/v1/secrets").json()["stale"] == []

    from app.api.routes import get_secret_value
    with SessionLocal() as db:
        assert get_secret_value(db, "STRIPE_KEY", "user-rotate") == "sk_live_123"


def test_secrets_refuse_to_store_without_a_key(monkeypatch):
    monkeypatch.delenv("DEVMIND_KEK_V1", raising=False)
    monkeypatch.delenv("DEVMIND_KEK_V2", raising=False)
    _as("user-novault")
    r = c.post("/api/v1/secrets", json={"name": "TOKEN", "value": "x"})
    assert r.status_code == 503 and r.headers["X-Vault"] == "unconfigured"
