"""Build pipeline (Mode A): idea → generated project → verified → optional publish.

Deterministic generation with real verification:

    spec → generate files → write workspace → git init/commit
         → compile check → run the project's own test suite → security scan
         → (optional) create GitHub repo, push, report

Nothing is called "done" until the generated project's tests pass in the sandbox.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
import uuid

from execution.git import gitops
from execution.sandbox.sandbox import SandboxPolicy, run_command
from packages.event_system.events import bus
from packages.github_client.github_client import GitHubClient, GitHubError
from packages.quality.security_scanner import scan_path
from packages.quality.test_runner import run_tests
from packages.repository_indexer.indexer import analyse_repo
from packages.scaffold.generator import generate, write_project
from packages.scaffold.spec import KNOWN_FEATURES, ScaffoldSpec

BUILD_ROOT = os.environ.get("DEVMIND_BUILD_ROOT", os.path.join(os.getcwd(), "var", "builds"))
FEATURE_HINTS = {
    "auth": ("auth", "login", "signup", "jwt", "user", "account", "role"),
    "billing": ("billing", "payment", "stripe", "subscription", "invoice", "plan"),
    "docker": ("docker", "container", "compose"),
    "ci": ("ci", "pipeline", "github actions", "workflow"),
    "sqlite": ("sqlite", "database", "persist", "storage", "postgres"),
}


def derive_spec(name: str, description: str, features: list[str] | None = None,
                resources: list[str] | None = None) -> ScaffoldSpec:
    """Infer features/resources from the description when not supplied explicitly."""
    text = f"{name} {description}".lower()
    if features:
        chosen = [f for f in features if f in KNOWN_FEATURES]
    else:
        chosen = ["crud", "tests", "sqlite", "docs"]
        for feature, words in FEATURE_HINTS.items():
            if feature not in chosen and any(word in text for word in words):
                chosen.append(feature)
    generic = {"app", "application", "team", "user", "system", "site", "platform",
               "business", "company", "people", "customer", "client"}
    if resources:
        chosen_resources = resources
    else:
        found = re.findall(r"(?:for|manage|track|store|list)\s+([a-z][a-z]{2,18}s)\b", text)
        candidates = [w.rstrip("s") for w in found if w.rstrip("s") not in generic]
        chosen_resources = candidates[:3] or ["item"]
    return ScaffoldSpec(name=name or "New App", description=description,
                        features=chosen, resources=chosen_resources)


class BuildPipeline:
    def run(self, project_id: str, name: str, description: str,
            features: list[str] | None = None, resources: list[str] | None = None,
            publish: bool = False, channel: str | None = None) -> dict:
        started = time.time()
        build_id = f"build_{uuid.uuid4().hex[:10]}"
        channel = channel or build_id
        workdir = os.path.join(os.environ.get("DEVMIND_BUILD_ROOT", BUILD_ROOT), build_id)
        report: dict = {
            "build_id": build_id, "channel": channel, "project_id": project_id,
            "name": name, "description": description, "steps": [], "timeline": [],
            "status": "RUNNING", "errors": [], "path": workdir, "publish": publish,
        }

        def emit(type_: str, **payload) -> None:
            report["timeline"].append({"type": type_, **payload,
                                       "at": round(time.time() - started, 3)})
            bus.publish({"channel": channel, "type": type_, **payload})

        def step(name_: str, status: str, detail: str = "", **extra) -> None:
            report["steps"].append({"step": name_, "status": status, "detail": detail, **extra})
            emit("step", name=name_, status=status, detail=detail)

        emit("build.started", build_id=build_id, name=name)

        # 1. spec ---------------------------------------------------------
        spec = derive_spec(name, description, features, resources)
        report["spec"] = spec.to_dict()
        step("spec", "ok", f"{len(spec.features)} features · resources: {', '.join(spec.resources)}")

        try:
            # 2. generate -------------------------------------------------
            files = generate(spec)
            os.makedirs(workdir, exist_ok=True)
            written = write_project(workdir, files)
            report["files"] = written
            step("generate", "ok", f"{len(written)} files", files=len(written))

            # 3. git ------------------------------------------------------
            try:
                subprocess.run(["git", "init", "-q", "-b", "main", workdir], check=True, timeout=30)
                gitops.commit_all(workdir, f"chore: scaffold {spec.name} by DevMind AI")
                step("git", "ok", "initial commit")
            except Exception as exc:  # noqa: BLE001
                step("git", "skipped", f"git unavailable: {exc}")

            # 4. compile check -------------------------------------------
            compile_result = run_command(
                ["python3", "-m", "compileall", "-q", "backend"],
                cwd=workdir, policy=SandboxPolicy(timeout_s=120))
            step("compile", "ok" if compile_result.ok else "failed",
                 (compile_result.stderr or compile_result.stdout)[-300:] or "all modules compile")

            # 5. generated test suite -------------------------------------
            tests = run_tests(workdir)
            report["verification"] = {"tests": tests}
            step("tests", "ok" if tests.get("ok") else "failed",
                 f"{tests.get('passed', 0)} passed / {tests.get('failed', 0)} failed")

            # 6. security ------------------------------------------------
            security = scan_path(workdir)
            report["verification"]["security"] = security
            step("security", "ok" if security["passed"] else "failed", security["summary"])

            # 7. analysis (for the UI + report) --------------------------
            analysis = analyse_repo(workdir)
            report["analysis"] = {k: v for k, v in analysis.items() if k != "files"}
            step("analyse", "ok", analysis.get("summary", ""))

            # 8. optional publish ----------------------------------------
            if publish:
                token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
                client = GitHubClient(token=token)
                try:
                    repo = client.create_repo(spec.slug, description=spec.description, private=True)
                    report["repository"] = repo
                    step("publish", "ok", repo.get("html_url", ""))
                    if not repo.get("simulated"):
                        push = gitops.push(workdir, "main", token=token)
                        step("push", "ok" if push["ok"] else "failed",
                             "" if push["ok"] else push["stderr"][:200])
                except GitHubError as exc:
                    step("publish", "failed", str(exc))
                    report["errors"].append(f"publish failed: {exc}")
            else:
                step("publish", "skipped", "publish disabled")

            verified = bool(tests.get("ok")) and bool(security["passed"]) and compile_result.ok
            report["verified"] = verified
            status = "COMPLETED" if verified and not report["errors"] else "BLOCKED"
            return self._finish(report, started, emit, status)
        except Exception as exc:  # noqa: BLE001
            report["errors"].append(str(exc))
            step("pipeline", "failed", str(exc))
            return self._finish(report, started, emit, "FAILED")

    def _finish(self, report: dict, started: float, emit, status: str) -> dict:
        report["status"] = status
        report["duration_ms"] = int((time.time() - started) * 1000)
        tests = report.get("verification", {}).get("tests", {})
        sec = report.get("verification", {}).get("security", {})
        report["report"] = (
            f"{status}: {report['spec']['name']} — {len(report.get('files', []))} files, "
            f"{tests.get('passed', 0)}/{tests.get('passed', 0) + tests.get('failed', 0)} tests, "
            f"security {sec.get('score', 'n/a')}/100, "
            f"features: {', '.join(report['spec']['features'])}."
        )
        emit({"COMPLETED": "build.completed", "FAILED": "build.failed"}.get(status, "build.blocked"),
             status=status, report=report["report"], files=len(report.get("files", [])))
        bus.close(report["channel"], reason=status)
        return report


build_pipeline = BuildPipeline()


def list_project_files(path: str, max_files: int = 200, max_chars: int = 40_000) -> list[dict]:
    """Project file tree with contents, for the in-browser editor."""
    if not os.path.isdir(path):
        return []
    skip = {"node_modules", ".git", "__pycache__", ".next", ".devmind-venv", "var"}
    entries: list[dict] = []
    root = os.path.realpath(path)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in skip and (not d.startswith(".") or d == ".github"))
        for filename in sorted(filenames):
            if filename.endswith((".pyc", ".db")):
                continue
            full = os.path.join(dirpath, filename)
            rel = os.path.relpath(full, root)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            if size > max_chars:
                continue
            try:
                with open(full, "r", encoding="utf-8") as fh:
                    content = fh.read()
            except (OSError, UnicodeDecodeError):
                continue
            entries.append({"path": rel, "size": size, "content": content,
                            "language": _language(rel)})
            if len(entries) >= max_files:
                return entries
    return entries


def _language(path: str) -> str:
    return {
        ".py": "python", ".tsx": "typescript", ".ts": "typescript", ".js": "javascript",
        ".json": "json", ".md": "markdown", ".yml": "yaml", ".yaml": "yaml",
        ".css": "css", ".txt": "text", ".ini": "ini", ".toml": "toml",
    }.get(os.path.splitext(path)[1], "plaintext")
