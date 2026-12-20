"""Deployment service: orchestration, policy and event emission."""
from __future__ import annotations

import time
import uuid

from packages.deploy.base import ENVIRONMENTS, DeploymentResult, get_provider, requires_approval
from packages.event_system.events import bus


def deploy_project(source_dir: str, *, build_name: str, environment: str = "preview",
                   provider_name: str = "local", approve: bool = False,
                   channel: str | None = None) -> dict:
    channel = channel or f"deploy_{uuid.uuid4().hex[:10]}"
    started = time.time()

    def emit(type_: str, **payload) -> None:
        bus.publish({"channel": channel, "type": type_, **payload})

    if environment not in ENVIRONMENTS:
        result = DeploymentResult(False, provider_name, environment, "blocked",
                                  detail=f"unknown environment '{environment}'")
        emit("deploy.blocked", detail=result.detail)
        bus.close(channel, reason="BLOCKED")
        return {**result.to_dict(), "channel": channel}

    emit("deploy.started", provider=provider_name, environment=environment, build=build_name)
    try:
        provider = get_provider(provider_name)
    except ValueError as exc:
        emit("deploy.failed", detail=str(exc))
        bus.close(channel, reason="FAILED")
        return {"ok": False, "provider": provider_name, "environment": environment,
                "status": "blocked", "detail": str(exc), "logs": [], "channel": channel,
                "duration_ms": int((time.time() - started) * 1000),
                "url": "", "dry_run": False, "approval_required": False}

    if requires_approval(environment) and not approve:
        result = DeploymentResult(False, provider_name, environment, "blocked",
                                  approval_required=True,
                                  detail="production deployments require explicit approval")
        emit("deploy.blocked", detail=result.detail, approval_required=True)
        bus.close(channel, reason="BLOCKED")
        return {**result.to_dict(), "channel": channel}

    result = provider.deploy(source_dir, environment=environment, name=build_name, approve=approve)
    emit("deploy.logs", logs=result.logs)
    emit({"deployed": "deploy.completed", "dry_run": "deploy.dry_run",
          "blocked": "deploy.blocked"}.get(result.status, "deploy.failed"),
         url=result.url, status=result.status, detail=result.detail)
    bus.close(channel, reason=result.status.upper())
    return {**result.to_dict(), "channel": channel,
            "duration_ms": result.duration_ms or int((time.time() - started) * 1000)}
