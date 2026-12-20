import tempfile

import pytest

from packages.deploy.base import ENVIRONMENTS, get_provider, provider_status, requires_approval
from packages.deploy.local import LocalProvider, free_port
from packages.deploy.service import deploy_project
from packages.deploy.vercel import VercelProvider
from packages.event_system.events import bus
from packages.scaffold.generator import generate, write_project
from packages.scaffold.spec import ScaffoldSpec


@pytest.fixture()
def project(tmp_path):
    write_project(str(tmp_path), generate(
        ScaffoldSpec("Deploy Demo", features=["crud"], resources=["task"])))
    return str(tmp_path)


def test_provider_status_reports_availability(monkeypatch):
    monkeypatch.delenv("VERCEL_TOKEN", raising=False)
    status = provider_status()
    assert status["local"]["available"] is True
    assert status["vercel"]["available"] is False


def test_local_smoke_deploy_boots_and_stops(project):
    result = LocalProvider().deploy(project, environment="preview", name="demo")
    assert result.ok and result.status == "deployed"
    assert result.url.startswith("http://127.0.0.1:")
    assert any(line.startswith("health:") and '"ok"' in line for line in result.logs)
    assert any("stopped" in line or "killed" in line for line in result.logs)


def test_local_deploy_rejects_non_project(tmp_path):
    result = LocalProvider().deploy(str(tmp_path), environment="preview", name="empty")
    assert result.ok is False and "no backend" in result.detail


def test_production_requires_approval(project):
    bus.reset()
    result = deploy_project(project, build_name="demo", environment="production",
                            provider_name="local", approve=False, channel="dep-pol")
    assert result["status"] == "blocked" and result["approval_required"] is True
    assert result["url"] == ""
    events = [e["type"] for e in bus.history("dep-pol")]
    assert "deploy.blocked" in events


def test_unknown_environment_is_blocked(project):
    result = deploy_project(project, build_name="demo", environment="moon", provider_name="local")
    assert result["status"] == "blocked"


def test_unknown_provider_is_blocked(project):
    result = deploy_project(project, build_name="demo", provider_name="heroku")
    assert result["status"] == "blocked" and "unknown provider" in result["detail"]


def test_vercel_without_token_is_dry_run(project, monkeypatch):
    monkeypatch.delenv("VERCEL_TOKEN", raising=False)
    result = deploy_project(project, build_name="demo", provider_name="vercel", environment="preview")
    assert result["status"] == "dry_run" and result["dry_run"] is True
    assert result["ok"] is False


def test_vercel_production_blocked_before_api_call(project, monkeypatch):
    monkeypatch.setenv("VERCEL_TOKEN", "fake-token")
    result = deploy_project(project, build_name="demo", provider_name="vercel",
                            environment="production", approve=False)
    assert result["status"] == "blocked" and result["approval_required"] is True


def test_helpers():
    assert requires_approval("production") and not requires_approval("preview")
    assert "production" in ENVIRONMENTS
    assert free_port() > 0
    assert isinstance(VercelProvider().available(), bool)
    with pytest.raises(ValueError):
        get_provider("nope")
