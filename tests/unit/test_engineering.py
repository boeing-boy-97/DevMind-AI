import asyncio
from agents.orchestrator.engineering import apply_patches, pipeline


def test_apply_patches_rejects_path_escape(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    applied = apply_patches(str(tmp_path), [{"file": "../../etc/passwd", "find": "x", "replace": "y"}])
    assert applied[0]["ok"] is False
    assert "traversal" in applied[0]["reason"] or "escapes" in applied[0]["reason"]


def test_apply_patches_requires_anchor(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    assert apply_patches(str(tmp_path), [{"file": "a.py", "find": "nope", "replace": "y"}])[0]["ok"] is False
    assert apply_patches(str(tmp_path), [{"file": "a.py", "find": "x = 1", "replace": "x = 2"}])[0]["ok"] is True
    assert (tmp_path / "a.py").read_text().startswith("x = 2")


def test_pipeline_runs_end_to_end_on_local_repo(tmp_path):
    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a + b\n")
    (tmp_path / "test_calc.py").write_text("from calc import add\n\ndef test_add():\n    assert add(1, 2) == 3\n")
    report = asyncio.run(pipeline.run("p1", str(tmp_path), "Verify the calculator", open_pr=False))
    assert report["status"] in ("COMPLETED", "BLOCKED")
    assert report["analysis"]["primary_language"] == "Python"
    assert report["verification"]["tests"]["passed"] >= 1
    assert any(s["step"] == "baseline_tests" for s in report["steps"])
    assert "report" in report


def _fake_router(monkeypatch, text: str):
    from packages.model_router.router import router as model_router

    async def complete(task_type: str, prompt: str, context: dict | None = None):
        return {"text": text, "model": "fake-1", "provider": "fake",
                "usage": {"total_tokens": 42, "prompt_tokens": 20, "completion_tokens": 22}}

    monkeypatch.setattr(model_router, "complete", complete, raising=True)


def test_repair_loop_fixes_failing_test_with_model_patches(tmp_path, monkeypatch):
    import json
    from packages.event_system.events import bus

    bus.reset()
    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    (tmp_path / "test_calc.py").write_text(
        "from calc import add\n\ndef test_add():\n    assert add(1, 2) == 3\n")

    payload = json.dumps({"patches": [{"file": "calc.py", "find": "return a - b",
                                       "replace": "return a + b"}],
                          "reasoning": "subtraction instead of addition"})
    _fake_router(monkeypatch, f"Root cause found.\n```json\n{payload}\n```")

    report = asyncio.run(pipeline.run("p1", str(tmp_path), "fix the calculator",
                                      open_pr=False, channel="chan-repair"))
    assert report["repair_attempts"] == 1
    assert report["verification"]["tests"]["failed"] == 0
    assert report["verified"] is True
    assert report["status"] == "COMPLETED"
    assert (tmp_path / "calc.py").read_text().strip().endswith("return a + b")
    events = [e["type"] for e in bus.history("chan-repair")]
    assert "patch.applied" in events and events[-1] == "channel.closed"


def test_failing_suite_without_fix_is_blocked_not_completed(tmp_path, monkeypatch):
    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    (tmp_path / "test_calc.py").write_text(
        "from calc import add\n\ndef test_add():\n    assert add(1, 2) == 3\n")
    _fake_router(monkeypatch, "I cannot determine the fix without more context.")

    report = asyncio.run(pipeline.run("p1", str(tmp_path), "fix it", open_pr=False))
    assert report["status"] == "BLOCKED"
    assert report["verified"] is False
    assert report["repair_attempts"] == 0
