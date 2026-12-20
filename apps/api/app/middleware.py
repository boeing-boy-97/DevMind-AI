"""Cross-cutting HTTP guards: rate limits, security headers, request-body caps.

Pure ASGI (not ``BaseHTTPMiddleware``) so server-sent events keep streaming without
buffering. Each guard is opt-out via configuration, never opt-in-by-accident.
"""
from __future__ import annotations

import base64
import json
import logging
import os
from typing import Iterable, Optional

from packages.security.ratelimit import ConcurrencyLimiter, Decision, RateLimiter, classify

log = logging.getLogger("devmind.middleware")

EXEMPT_PATHS = ("/health", "/docs", "/openapi.json", "/redoc")
HEAVY_PATH_FRAGMENTS = ("/workflows", "/engineering", "/builds", "/testing", "/deployments",
                        "/debugging", "/security", "/repositories/analyse", "/secrets/rotate")
MAX_BODY_BYTES = int(os.getenv("DEVMIND_MAX_BODY_BYTES", str(1 << 20)))  # 1 MiB

_BASE_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
    (b"x-permitted-cross-domain-policies", b"none"),
]


def _client_ip(scope) -> str:
    headers = dict(scope.get("headers") or [])
    forwarded = headers.get(b"x-forwarded-for")
    if forwarded:
        return forwarded.split(b",")[0].strip().decode("latin-1", "replace")
    client = scope.get("client")
    return client[0] if client else "unknown"


def _token_claims(scope) -> dict:
    """Read the *unverified* plan/sub for rate-limit bucketing only.

    Never used for authorization — signature and claims are checked in `auth`.
    A forged token gains nothing: it either fails auth or gets the same limits.
    """
    headers = dict(scope.get("headers") or [])
    raw = headers.get(b"authorization", b"").decode("latin-1")
    if not raw.lower().startswith("bearer "):
        return {}
    parts = raw.split(" ", 1)[1].strip().split(".")
    if len(parts) != 3:
        return {}
    try:
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload))
        return claims if isinstance(claims, dict) else {}
    except Exception:  # noqa: BLE001 - malformed token is simply unauthenticated
        return {}


def identify(scope) -> tuple[str, str]:
    """(rate-limit identity, plan hint)."""
    claims = _token_claims(scope)
    sub = claims.get("sub")
    if sub:
        meta = claims.get("app_metadata") or {}
        return f"user:{sub}", str(meta.get("plan") or "free").lower()
    return f"ip:{_client_ip(scope)}", "free"


class SecurityHeadersMiddleware:
    def __init__(self, app, *, hsts: bool = True) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                present = {k.lower() for k, _ in headers}
                for key, value in _BASE_HEADERS:
                    if key not in present:
                        headers.append((key, value))
                if self.hsts and b"strict-transport-security" not in present:
                    proto = dict(scope.get("headers") or []).get(b"x-forwarded-proto", b"")
                    if scope.get("scheme") == "https" or proto == b"https":
                        headers.append((b"strict-transport-security",
                                        b"max-age=63072000; includeSubDomains"))
                if scope["path"].startswith("/api/"):
                    headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodyLimitMiddleware:
    """Reject oversized bodies early (413) and cap streamed uploads."""

    def __init__(self, app, *, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared:
            try:
                if int(declared) > self.max_bytes:
                    return await _json_response(send, 413, "request body too large",
                                                {"code": "body_too_large",
                                                 "max_bytes": self.max_bytes})
            except ValueError:
                return await _json_response(send, 400, "invalid content-length",
                                            {"code": "bad_content_length"})

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _BodyTooLarge()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodyTooLarge:
            await _json_response(send, 413, "request body too large",
                                 {"code": "body_too_large", "max_bytes": self.max_bytes})


class _BodyTooLarge(Exception):
    pass


class RateLimitMiddleware:
    """Per-identity token buckets. Returns 429 with `Retry-After`, never a hang."""

    def __init__(self, app, *, limiter: Optional[RateLimiter] = None,
                 limiter_provider=None,
                 heavy_paths: Iterable[str] = HEAVY_PATH_FRAGMENTS,
                 exempt: Iterable[str] = EXEMPT_PATHS, enabled: bool = True) -> None:
        self.app = app
        self.limiter = limiter or RateLimiter()
        self.limiter_provider = limiter_provider
        self.heavy_paths = tuple(heavy_paths)
        self.exempt = tuple(exempt)
        self.enabled = enabled

    def limiter_for(self, scope) -> RateLimiter:
        if self.limiter_provider is not None:
            return self.limiter_provider()
        return self.limiter

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not self.enabled:
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        if any(path.startswith(p) for p in self.exempt):
            return await self.app(scope, receive, send)

        identity, plan = identify(scope)
        rule = classify(scope.get("method", "GET"), path, heavy_paths=self.heavy_paths)
        decision: Decision = self.limiter_for(scope).check(identity, rule, plan=plan)
        if not decision.allowed:
            log.warning("rate limited %s on %s %s (rule=%s)", identity, scope["method"],
                        path, decision.rule)
            return await _json_response(
                send, 429, "rate limit exceeded",
                {"code": "rate_limited", "rule": decision.rule,
                 "retry_after": round(decision.retry_after, 2)},
                extra_headers=decision.headers())

        async def send_with_limits(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                for key, value in decision.headers().items():
                    headers.append((key.lower().encode(), value.encode()))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_limits)


async def _json_response(send, status: int, detail: str, extra: dict | None = None,
                         extra_headers: dict[str, str] | None = None) -> None:
    payload = json.dumps({"detail": detail, **(extra or {})}).encode()
    headers = [(b"content-type", b"application/json"),
               (b"content-length", str(len(payload)).encode())]
    for key, value in (extra_headers or {}).items():
        headers.append((key.lower().encode(), value.encode()))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": payload})


__all__ = ["SecurityHeadersMiddleware", "BodyLimitMiddleware", "RateLimitMiddleware",
           "ConcurrencyLimiter", "identify"]
