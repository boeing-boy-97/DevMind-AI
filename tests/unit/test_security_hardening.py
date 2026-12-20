"""Auth, rate limiting and stream-cap semantics."""
import os
import secrets as pysecrets
import time

import pytest

from packages.security import ratelimit as rl
from packages.security.tokens import (NeedsRemoteCheck, Principal, TokenError, auth_mode,
                                      decode_token, demo_token, peek_header,
                                      principal_from_claims)

# Generated per run — a test must never carry a literal credential.
SECRET = pysecrets.token_urlsafe(32)
OTHER_SECRET = pysecrets.token_urlsafe(32)


def _claims(**over):
    now = int(time.time())
    token = demo_token(Principal(id="u-1", email="a@b.c"), SECRET)
    base = decode_token(token, secret=SECRET)
    base.update(over)
    return base


def test_valid_token_decodes():
    token = demo_token(Principal(id="u-1", email="a@b.c"), SECRET)
    assert decode_token(token, secret=SECRET)["sub"] == "u-1"


def test_token_without_expiry_is_rejected():
    from jose import jwt
    token = jwt.encode({"sub": "u-1"}, SECRET, algorithm="HS256")
    with pytest.raises(TokenError):
        decode_token(token, secret=SECRET)


def test_expired_and_wrongly_signed_tokens_are_rejected():
    from jose import jwt
    expired = jwt.encode({"sub": "u", "exp": int(time.time()) - 5}, SECRET, algorithm="HS256")
    with pytest.raises(TokenError):
        decode_token(expired, secret=SECRET)
    good = demo_token(Principal(id="u-1", email="a@b.c"), SECRET)
    with pytest.raises(TokenError):
        decode_token(good, secret=OTHER_SECRET)


def test_algorithm_confusion_is_refused():
    from jose import jwt
    token = jwt.encode({"sub": "u", "exp": int(time.time()) + 60}, SECRET, algorithm="HS256")
    with pytest.raises(NeedsRemoteCheck):
        decode_token(token, secret=SECRET, algorithms=("RS256",))


def test_malformed_token_and_header():
    with pytest.raises(TokenError):
        peek_header("not-a-token")
    with pytest.raises(TokenError):
        decode_token("a.b.c", secret=SECRET)


def test_service_role_and_missing_subject_are_refused():
    hmac_claims = _claims()
    hmac_claims["role"] = "service_role"
    with pytest.raises(TokenError):
        principal_from_claims(hmac_claims)
    with pytest.raises(TokenError):
        principal_from_claims({"email": "x@y.z"})


def test_principal_is_built_from_supabase_claims():
    principal = principal_from_claims({
        "sub": "abc", "email": "dev@example.com", "role": "authenticated",
        "app_metadata": {"role": "admin", "workspace_id": "ws_1", "plan": "pro"}})
    assert principal.id == "abc" and principal.role == "admin"
    assert principal.workspace_id == "ws_1" and principal.plan == "pro"
    assert principal.is_admin is True


def test_auth_mode_fails_closed_in_production(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)
    monkeypatch.setenv("DEVMIND_ENV", "production")
    assert auth_mode() == "misconfigured"
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)
    assert auth_mode() == "enforced"
    monkeypatch.delenv("SUPABASE_JWT_SECRET")
    monkeypatch.setenv("DEVMIND_ENV", "development")
    assert auth_mode() == "dev"


# -- rate limiting ----------------------------------------------------------
class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_token_bucket_bursts_then_refills():
    clock = Clock()
    limiter = rl.RateLimiter({"read": rl.Rule(limit=60, window_s=60, burst=2)}, clock=clock)
    assert limiter.check("u", "read").allowed
    assert limiter.check("u", "read").allowed
    blocked = limiter.check("u", "read")
    assert blocked.allowed is False and blocked.retry_after > 0
    assert "Retry-After" in blocked.headers()
    clock.now += 1.0  # 1 token/s refill
    assert limiter.check("u", "read").allowed


def test_limits_are_per_identity():
    limiter = rl.RateLimiter({"read": rl.Rule(limit=60, window_s=60, burst=1)})
    assert limiter.check("a", "read").allowed
    assert limiter.check("b", "read").allowed
    assert limiter.check("a", "read").allowed is False


def test_plan_multiplier_scales_budget():
    limiter = rl.RateLimiter({"read": rl.Rule(limit=10, window_s=60, burst=10)})
    free = limiter.check("a", "read", plan="free")
    pro = limiter.check("a", "read", plan="pro")
    assert pro.limit == free.limit * 5


def test_bucket_map_is_bounded():
    limiter = rl.RateLimiter({"read": rl.Rule(limit=5)}, max_keys=3)
    for i in range(50):
        limiter.check(f"u{i}", "read")
    assert limiter.stats()["keys"] <= 3


def test_rule_validation():
    with pytest.raises(ValueError):
        rl.Rule(limit=0)
    with pytest.raises(ValueError):
        rl.Rule(limit=1, window_s=0)


def test_concurrency_limiter_caps_and_releases():
    cap = rl.ConcurrencyLimiter(max_per_key=2)
    assert cap.acquire("u") and cap.acquire("u")
    assert cap.acquire("u") is False
    cap.release("u")
    assert cap.acquire("u") is True
    cap.release("u"); cap.release("u"); cap.release("u")
    assert cap.active("u") == 0


def test_rules_can_be_tuned_from_the_environment():
    limiter = rl.RateLimiter.from_env({"DEVMIND_RATE_READ_PER_MIN": "7",
                                       "DEVMIND_RATE_RUN_PER_MIN": "not-a-number"})
    assert limiter.rules["read"].limit == 7
    assert limiter.rules["run"].limit == rl.DEFAULT_RULES["run"].limit
    assert limiter.rules["write"].limit == rl.DEFAULT_RULES["write"].limit


def test_classify_routes_heavy_work_to_run_budget():
    heavy = ("/builds", "/workflows")
    assert rl.classify("GET", "/api/v1/builds") == "read"
    assert rl.classify("POST", "/api/v1/builds", heavy_paths=heavy) == "run"
    assert rl.classify("POST", "/api/v1/projects", heavy_paths=heavy) == "write"
