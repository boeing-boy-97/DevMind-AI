import subprocess

import pytest

from packages.scaffold.generator import generate, write_project
from packages.scaffold.spec import ScaffoldSpec


def test_spec_filters_unknown_features_and_slugs():
    spec = ScaffoldSpec("My Invoice App!", features=["crud", "nonsense", "auth"],
                        resources=["Invoice", "customer"])
    assert spec.slug == "my-invoice-app"
    assert spec.package == "my_invoice_app"
    assert spec.features == ["crud", "auth"]
    assert spec.resources == ["invoice", "customer"]


def test_generates_expected_structure():
    files = generate(ScaffoldSpec("Shop", features=["crud", "tests", "auth", "docker", "ci"],
                                  resources=["product"]))
    for path in ("backend/app/main.py", "backend/tests/test_api.py", "frontend/app/page.tsx",
                 "frontend/package.json", "README.md", ".gitignore", "pytest.ini",
                 "backend/Dockerfile", ".github/workflows/ci.yml", ".env.example"):
        assert path in files, path
    assert "/api/v1/products" in files["backend/app/main.py"]
    assert "/api/v1/auth/login" in files["backend/app/main.py"]


def test_optional_features_are_absent_when_not_requested():
    files = generate(ScaffoldSpec("Bare", features=["crud"], resources=["thing"]))
    assert "/api/v1/auth/login" not in files["backend/app/main.py"]
    assert "backend/Dockerfile" not in files


def test_written_python_compiles(tmp_path):
    files = generate(ScaffoldSpec("Compile Me", features=["crud", "auth"], resources=["note"]))
    write_project(str(tmp_path), files)
    result = subprocess.run(["python3", "-m", "compileall", "-q", str(tmp_path / "backend")],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_write_project_blocks_traversal(tmp_path):
    with pytest.raises(ValueError):
        write_project(str(tmp_path), {"../escape.py": "x = 1"})


def test_generated_project_tests_pass(tmp_path):
    """The generator's contract: the project it emits has a green suite."""
    files = generate(ScaffoldSpec("Verified", description="demo",
                                  features=["crud", "tests", "auth"], resources=["task"]))
    write_project(str(tmp_path), files)
    result = subprocess.run(["python3", "-m", "pytest", "-q"], cwd=tmp_path,
                            capture_output=True, text=True, timeout=180)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1000:]
