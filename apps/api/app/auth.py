"""Authentication: verify Supabase JWTs, fail closed, and expose a tenancy principal.

Three modes, decided in one place (`packages.security.tokens.auth_mode`):

* ``enforced``  — ``SUPABASE_URL``/``SUPABASE_JWT_SECRET`` set: tokens are verified
  locally (HS* with the shared secret) or against the IdP for asymmetric keys.
* ``dev``       — nothing configured and not production: a single local principal.
* ``misconfigured`` — production without auth config: every request is refused with
  503. A production API must never fall back to "everyone is an owner".

Every response carries a persistent ``principal`` dict (id, email, role, workspace_id,
plan) so routes can scope data by tenant and audit who did what.
"""
from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from typing import Callable, Optional

import httpx
from fastapi import Depends, Header, HTTPException

from packages.http_ssl import verify_path
from packages.security.tokens import (NeedsRemoteCheck, Principal, TokenError,
                                      auth_mode, decode_token, peek_header,
                                      principal_from_claims)

log = logging.getLogger("devmind.auth")

DEV_PRINCIPAL = {"id": "dev-user", "email": "dev@devmind.ai", "role": "owner",
                 "workspace_id": "ws_dev", "plan": "pro"}

_REMOTE_TTL_S = 60.0
_MAX_CACHE = 512


class _RemoteCache:
    """Tiny token-introspection cache so we do not call the IdP on every request."""

    def __init__(self, ttl: float = _REMOTE_TTL_S, max_entries: int = _MAX_CACHE) -> None:
        self.ttl = ttl
        self.max_entries = max_entries
        self._data: dict[str, tuple[float, dict]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def key(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def get(self, token: str) -> Optional[dict]:
        with self._lock:
            entry = self._data.get(self.key(token))
            if not entry:
                return None
            expires, principal = entry
            if expires < time.time():
                self._data.pop(self.key(token), None)
                return None
            return principal

    def put(self, token: str, principal: dict) -> None:
        with self._lock:
            if len(self._data) >= self.max_entries:
                oldest = min(self._data, key=lambda k: self._data[k][0])
                self._data.pop(oldest, None)
            self._data[self.key(token)] = (time.time() + self.ttl, principal)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


_remote_cache = _RemoteCache()


def _verify_remote(token: str) -> dict:
    """Ask Supabase who this token belongs to (covers asymmetric/JWKS keys)."""
    cached = _remote_cache.get(token)
    if cached:
        return cached
    base = (os.getenv("SUPABASE_URL") or "").rstrip("/")
    anon = os.getenv("SUPABASE_ANON_KEY") or ""
    if not base or not anon:
        raise TokenError("cannot verify token: no SUPABASE_JWT_SECRET and no anon key")
    try:
        with httpx.Client(timeout=5.0, verify=verify_path()) as client:
            resp = client.get(f"{base}/auth/v1/user",
                              headers={"Authorization": f"Bearer {token}", "apikey": anon})
    except httpx.HTTPError as exc:
        raise TokenError(f"identity provider unreachable: {exc}") from exc
    if resp.status_code != 200:
        raise TokenError("identity provider rejected the token")
    data = resp.json()
    claims = {"sub": data.get("id"), "email": data.get("email"),
              "role": (data.get("app_metadata") or {}).get("role") or "authenticated",
              "app_metadata": data.get("app_metadata") or {},
              "user_metadata": data.get("user_metadata") or {}}
    principal = principal_from_claims(claims, default_role="owner").as_dict()
    _remote_cache.put(token, principal)
    return principal


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": 'Bearer realm="devmind"'})


def resolve_principal(authorization: Optional[str]) -> dict:
    mode = auth_mode()
    if mode == "misconfigured":
        raise HTTPException(503, "authentication is not configured on this deployment")
    if mode == "dev":
        return dict(DEV_PRINCIPAL)

    if not authorization or not authorization.lower().startswith("bearer "):
        raise _unauthorized("Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise _unauthorized("Missing bearer token")

    secret = os.getenv("SUPABASE_JWT_SECRET") or ""
    issuer = os.getenv("SUPABASE_JWT_ISSUER") or None
    audience = os.getenv("SUPABASE_JWT_AUDIENCE", "authenticated") or None
    if not secret and not os.getenv("SUPABASE_URL"):
        raise _unauthorized("No verification key configured")

    try:
        if secret:
            try:
                claims = decode_token(token, secret=secret, issuer=issuer, audience=audience)
                return principal_from_claims(claims).as_dict()
            except NeedsRemoteCheck as exc:
                log.info("local verification skipped (%s); using IdP introspection", exc)
        return _verify_remote(token)
    except TokenError as exc:
        raise _unauthorized(str(exc)) from exc


def get_current_user(authorization: Optional[str] = Header(None)) -> dict:
    """FastAPI dependency: the authenticated principal."""
    return resolve_principal(authorization)


def require_role(*roles: str) -> Callable[[dict], dict]:
    """Dependency factory: allow only the given roles (403 otherwise)."""
    allowed = {r.lower() for r in roles}

    def dependency(user: dict = Depends(get_current_user)) -> dict:
        if str(user.get("role", "")).lower() not in allowed:
            raise HTTPException(403, f"role {user.get('role')!r} cannot perform this action")
        return user

    return dependency


def tenant_id(user: dict) -> str:
    """Stable tenant key used for scoping and rate limiting."""
    return str(user.get("workspace_id") or user.get("id") or "anonymous")


__all__ = ["get_current_user", "require_role", "resolve_principal", "tenant_id",
           "Principal", "peek_header", "DEV_PRINCIPAL"]
