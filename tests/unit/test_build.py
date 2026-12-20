import json
import os

from agents.orchestrator.build import build_pipeline, derive_spec, list_project_files
from packages.event_system.events import bus


def test_derive_spec_infers_features_and_resources():
    spec = derive_spec("Invoice App", "Track invoices for small teams with login and billing")
    assert "auth" in spec.features and "billing" in spec.features
    assert "invoice" in spec.resources
    assert "docker" not in spec.features


def test_derive_spec_respects_explicit_input():
    spec = derive_spec("X", "anything", features=["crud", "ci"], resources=["widget"])
    assert spec.features == ["crud", "ci"] and spec.resources == ["widget"]


def test_build_pipeline_generates_and_verifies(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVMIND_BUILD_ROOT", str(tmp_path))
    bus.reset()
    report = build_pipeline.run("p1", "Todo App", "Track tasks with login", channel="bchan")

    assert report["status"] == "COMPLETED"
    assert report["verified"] is True
    assert report["verification"]["tests"]["passed"] > 0
    assert report["verification"]["tests"]["failed"] == 0
    assert os.path.isfile(os.path.join(report["path"], "backend/app/main.py"))

    step_names = [s["step"] for s in report["steps"]]
    for required in ("spec", "generate", "compile", "tests", "security", "analyse"):
        assert required in step_names

    events = [e["type"] for e in bus.history("bchan")]
    assert events[0] == "build.started" and events[-1] == "channel.closed"
    assert "build.completed" in events


def test_build_files_are_listable(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVMIND_BUILD_ROOT", str(tmp_path))
    report = build_pipeline.run("p1", "Files Demo", "list files", channel="bfiles")
    files = list_project_files(report["path"])
    paths = {f["path"] for f in files}
    assert "README.md" in paths and "backend/app/main.py" in paths
    assert all(isinstance(json.dumps(f), str) for f in files)
    assert all("content" in f and "language" in f for f in files)
