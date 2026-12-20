"""Deployment provider abstraction.

Deploying means different things per target, so the pipeline talks to a
provider interface:

* ``local``  — boots the generated backend in a short-lived process, health-checks
  it, captures logs and tears it down. This proves the app actually starts.
* ``vercel`` — creates a real Vercel deployment when ``VERCEL_TOKEN`` is present.
  Without a token it returns a clearly-labelled dry-run plan and never touches
  anyone's account.

Production always requires explicit approval, regardless of provider.
"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field, asdict
from typing import Protocol

ENVIRONMENTS = {"preview", "staging", "production"}


@dataclass
class DeploymentResult:
    ok: bool
    provider: str
    environment: str
    status: str                      # deployed | failed | dry_run | blocked
    url: str = ""
    duration_ms: int = 0
    logs: list[str] = field(default_factory=list)
    detail: str = ""
    dry_run: bool = False
    approval_required: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


class DeploymentProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def deploy(self, source_dir: str, *, environment: str, name: str,
               approve: bool = False) -> DeploymentResult: ...


def requires_approval(environment: str) -> bool:
    return environment == "production"


def provider_status() -> dict:
    """What the UI shows in the Deployment Center."""
    from packages.deploy.local import LocalProvider
    from packages.deploy.vercel import VercelProvider

    local, vercel = LocalProvider(), VercelProvider()
    return {
        "local": {"available": local.available(), "label": "Local smoke deploy",
                  "detail": "Boots the generated API, health-checks it, streams logs, then stops it."},
        "vercel": {"available": vercel.available(), "label": "Vercel",
                   "detail": "Requires VERCEL_TOKEN. Dry-run plan otherwise; production needs approval."},
    }


def get_provider(name: str) -> DeploymentProvider:
    from packages.deploy.local import LocalProvider
    from packages.deploy.vercel import VercelProvider

    providers = {"local": LocalProvider, "vercel": VercelProvider}
    if name not in providers:
        raise ValueError(f"unknown provider '{name}' (available: {', '.join(providers)})")
    return providers[name]()


def resolve_backend_dir(build_path: str) -> str | None:
    """Locate the runnable backend inside a generated project."""
    candidates = [os.path.join(build_path, "backend"), build_path]
    for candidate in candidates:
        if os.path.isfile(os.path.join(candidate, "app", "main.py")):
            return candidate
    return None


def has_python_runtime() -> bool:
    import sys
    return shutil.which("uvicorn") is not None or shutil.which("python3") is not None or sys.executable is not None
