"""JWT verification for the API.

Verification is deliberately strict and fails closed:

* the token must have three segments and a supported algorithm
* `exp` is **required** (a token without an expiry is a token that never dies)
* signature is checked against the configured secret, never "decoded" only
* preview/service credentials (`role=service_role`) are refused on user routes

Anything we cannot verify locally is reported as `NeedsRemoteCheck` so the caller can
verify with the identity provider instead of guessing.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

SUPPORTED_ALGORITHMS = ("HS256", "HS384", "HS512", "RS256", "RS384", "RS512", "ES256", "ES384")

# Roles that must never authenticate against user-facing endpoints.
BLOCKED_ROLES = {"service_role", "supabase_admin", "anon"}


class TokenError(Exception):
    """Token is present but invalid — callers must answer 401."""


class NeedsRemoteCheck(TokenError):
    """Local verification is impossible (unknown key/algorithm) — ask the IdP."""


@dataclass(frozen=True)
class Principal:
    """The authenticated caller — the unit of tenancy and audit."""
    id: str
    email: str
    role: str = "owner"
    workspace_id: str = ""
    plan: str = "free"
    claims: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"id": self.id, "email": self.email, "role": self.role,
                "workspace_id": self.workspace_id, "plan": self.plan}

    @property
    def is_admin(self) -> bool:
        return self.role in ("owner", "admin")


def _b64url_decode(segment: str) -> bytes:
    import base64
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def peek_header(token: str) -> dict:
    """Read the (unverified) header — only used to choose a verification path."""
    parts = token.split(".")
    if len(parts) != 3 or not all(parts):
        raise TokenError("malformed token")
    import json
    try:
        header = json.loads(_b64url_decode(parts[0]))
    except Exception as exc:  # noqa: BLE001
        raise TokenError("malformed token header") from exc
    if not isinstance(header, dict):
        raise TokenError("malformed token header")
    return header


def decode_token(token: str, *, secret: str, issuer: Optional[str] = None,
                 audience: Optional[str] = None,
                 algorithms: tuple[str, ...] = SUPPORTED_ALGORITHMS) -> dict:
    """Verify signature + claims and return the claims."""
    header = peek_header(token)
    alg = header.get("alg", "")
    if alg not in algorithms:
        raise NeedsRemoteCheck(f"unsupported algorithm {alg!r}")
    if alg.startswith("HS") and not secret:
        raise NeedsRemoteCheck("no shared secret configured for HS* token")
    try:
        from jose import jwt
        from jose.exceptions import JOSEError
    except ModuleNotFoundError as exc:  # pragma: no cover - dependency is pinned
        raise NeedsRemoteCheck("python-jose not installed") from exc

    options = {"require_exp": True, "verify_aud": bool(audience), "verify_iss": bool(issuer)}
    try:
        claims = jwt.decode(token, secret, algorithms=[alg], audience=audience,
                            issuer=issuer, options=options)
    except JOSEError as exc:
        raise TokenError(str(exc)) from exc

    exp = claims.get("exp")
    if not isinstance(exp, (int, float)) or exp < time.time():
        raise TokenError("token expired")
    return claims


AUTHENTICATED_ROLE = "authenticated"


def principal_from_claims(claims: Mapping[str, Any], *, default_role: str = "owner") -> Principal:
    """Map IdP claims onto a Principal, refusing service credentials.

    Supabase puts the *database* role in `role` (usually `authenticated`) and the
    *application* role in `app_metadata.role`; the app role wins.
    """
    meta = claims.get("app_metadata") or {}
    role = meta.get("role") or claims.get("role") or default_role
    if role in BLOCKED_ROLES:
        raise TokenError(f"role {role!r} cannot access user endpoints")
    if role == AUTHENTICATED_ROLE:
        role = default_role
    sub = claims.get("sub") or claims.get("user_id")
    if not sub:
        raise TokenError("token has no subject")
    return Principal(
        id=str(sub),
        email=str(claims.get("email") or meta.get("email") or f"{sub}@unknown"),
        role=str(role),
        workspace_id=str(meta.get("workspace_id") or ""),
        plan=str(meta.get("plan") or "free"),
        claims=claims,
    )


def demo_token(principal: Principal, secret: str) -> str:
    """Mint a token for tests/local demo — never usable when auth is enforced."""
    from jose import jwt
    now = int(time.time())
    return jwt.encode({"sub": principal.id, "email": principal.email,
                       "role": principal.role, "iat": now, "exp": now + 3600},
                      secret, algorithm="HS256")


def auth_mode() -> str:
    """`enforced` | `dev` | `misconfigured` — the single source of truth."""
    env = os.getenv("DEVMIND_ENV", "development").lower()
    if os.getenv("SUPABASE_URL") or os.getenv("SUPABASE_JWT_SECRET"):
        return "enforced"
    if env in ("production", "prod", "staging"):
        return "misconfigured"
    return "dev"
