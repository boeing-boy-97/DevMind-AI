import asyncio
from agents.orchestrator.engineering import apply_patches, pipeline


def test_apply_patches_rejects_path_escape(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    applied = apply_patches(str(tmp_path), [{"file": "../../etc/passwd", "find": "x", "replace": "y"}])
    assert applied[0]["ok"] is False and "escapes" in applied[0]["reason"]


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
