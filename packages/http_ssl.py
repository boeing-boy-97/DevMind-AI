"""TLS verification helper.

Containers frequently ship a system CA bundle that differs from certifi's
(when a TLS-terminating proxy is in front of egress). Prefer the OS bundle and
fall back to certifi so outbound calls work in both plain and proxied setups.
Never disables verification.
"""
from __future__ import annotations

import os
import ssl

_SYSTEM_BUNDLES = (
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/pki/tls/certs/ca-bundle.crt",
    "/etc/ssl/cert.pem",
)


def verify_path() -> str | bool:
    for path in _SYSTEM_BUNDLES:
        if os.path.exists(path):
            return path
    try:
        import certifi

        return certifi.where()
    except Exception:
        return True


def verified_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    path = verify_path()
    if isinstance(path, str):
        context.load_verify_locations(path)
    return context
