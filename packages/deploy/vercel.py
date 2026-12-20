"""Vercel provider.

Real deployments only happen when ``VERCEL_TOKEN`` is configured; otherwise the
provider returns a **dry-run** plan so the pipeline stays honest and safe.
Production deployments additionally require explicit approval.
"""
from __future__ import annotations

import os

import httpx

from packages.deploy.base import DeploymentResult, requires_approval, resolve_backend_dir
from packages.http_ssl import verify_path

API = "https://api.vercel.com"


class VercelProvider:
    name = "vercel"

    def __init__(self, token: str | None = None):
        self.token = token or os.environ.get("VERCEL_TOKEN")

    def available(self) -> bool:
        return bool(self.token)

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=API, timeout=30.0, verify=verify_path(),
                            headers={"Authorization": f"Bearer {self.token}"})

    def deploy(self, source_dir: str, *, environment: str, name: str,
               approve: bool = False) -> DeploymentResult:
        plan = {
            "provider": "vercel",
            "project": name,
            "environment": environment,
            "source": source_dir,
            "steps": ["resolve project", "create deployment", "wait for READY", "return preview URL"],
        }
        if not self.token:
            return DeploymentResult(False, self.name, environment, "dry_run", dry_run=True,
                                    detail="VERCEL_TOKEN not configured — plan only",
                                    logs=[f"{k}: {v}" for k, v in plan.items()])
        if requires_approval(environment) and not approve:
            return DeploymentResult(False, self.name, environment, "blocked",
                                    approval_required=True,
                                    detail="production deployments require approval")
        if not resolve_backend_dir(source_dir):
            return DeploymentResult(False, self.name, environment, "blocked",
                                    detail="no deployable project found")

        try:
            with self._client() as client:
                projects = client.get("/v9/projects", params={"limit": 100})
                projects.raise_for_status()
                existing = {p.get("name") for p in projects.json().get("projects", [])}
                created = None
                if name not in existing:
                    created = client.post("/v10/projects", json={"name": name})
                    created.raise_for_status()
                deployment = client.post("/v13/deployments", json={
                    "name": name,
                    "target": "production" if environment == "production" else "preview",
                })
                if deployment.status_code >= 400:
                    return DeploymentResult(False, self.name, environment, "failed",
                                            detail=f"Vercel API {deployment.status_code}: {deployment.text[:300]}")
                data = deployment.json()
                url = data.get("url", "")
                return DeploymentResult(
                    ok=True, provider=self.name, environment=environment, status="deployed",
                    url=f"https://{url}" if url and not url.startswith("http") else url,
                    logs=[f"project: {name}", f"deployment id: {data.get('id')}",
                          f"state: {data.get('readyState', 'QUEUED')}"],
                    detail=f"Vercel deployment created for {name}",
                )
        except httpx.HTTPError as exc:
            return DeploymentResult(False, self.name, environment, "failed",
                                    detail=f"Vercel request failed: {exc}")
