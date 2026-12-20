from packages.quality.environment import _declared_test_deps, bootstrap, detect_ecosystem


def test_ecosystem_detection(tmp_path):
    assert detect_ecosystem(str(tmp_path)) is None
    (tmp_path / "requirements.txt").write_text("flask\n")
    assert detect_ecosystem(str(tmp_path)) == "python"


def test_parses_pep735_dependency_groups(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        """
[project]
name = "demo"

[dependency-groups]
tests = [
    "pytest",
    "freezegun>=1.0",
    "pytest-cov[all]",
]
docs = ["sphinx"]
""")
    deps = _declared_test_deps(str(tmp_path))
    assert "pytest" in deps and "freezegun" in deps and "pytest-cov" in deps
    assert "sphinx" not in deps


def test_parses_optional_dependencies(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        """
[project.optional-dependencies]
dev = ["ruff", "pytest==8.0.0"]
""")
    deps = _declared_test_deps(str(tmp_path))
    assert "pytest" in deps and "ruff" in deps


def test_bootstrap_without_manifest_is_noop(tmp_path):
    result = bootstrap(str(tmp_path))
    assert result["ran"] is False
