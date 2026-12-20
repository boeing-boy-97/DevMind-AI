from packages.repository_indexer.indexer import analyse_repo


def test_analysis_detects_language_framework_and_routes(tmp_path):
    (tmp_path / "main.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n@app.get('/items')\ndef items():\n    return []\n")
    (tmp_path / "requirements.txt").write_text("fastapi==0.110.0\npytest\n")
    (tmp_path / "test_main.py").write_text("def test_ok():\n    assert True\n")
    result = analyse_repo(str(tmp_path))
    assert result["primary_language"] == "Python"
    assert "FastAPI" in result["frameworks"]
    assert result["tests"]["has_tests"] is True
    assert any(r["path"] == "/items" for r in result["routes"])
    assert "fastapi" in result["dependencies"]


def test_missing_path_reports_error():
    assert "error" in analyse_repo("/nonexistent/path/xyz")


def test_pyproject_dependencies_are_parsed(tmp_path):
    (tmp_path / "pyproject.toml").write_text("""
[project]
name = "demo"
dependencies = [
    "fastapi>=0.110",
    "uvicorn[standard]==0.29.0",
]

[project.optional-dependencies]
dev = ["pytest", "ruff"]

[dependency-groups]
docs = ["sphinx"]
""")
    result = analyse_repo(str(tmp_path))
    deps = result["dependencies"]
    assert "fastapi" in deps and "uvicorn" in deps and "pytest" in deps and "ruff" in deps
    assert "sphinx" not in deps
