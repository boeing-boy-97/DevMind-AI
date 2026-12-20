"""Repository indexer.

Deterministic (non-LLM) analysis of an existing codebase: languages, frameworks,
dependencies, entrypoints, HTTP routes, tests, risk signals and a compact
architecture summary. The result feeds the LLM agents as grounding context so
they reason over facts instead of guessing.
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter

SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
    ".next", "out", "target", "coverage", ".mypy_cache", ".pytest_cache",
    ".turbo", ".idea", ".vscode", "vendor", "Pods", ".devmind-venv", "site-packages", ".tox",
}
TEXT_EXT = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".rb", ".php",
    ".cs", ".kt", ".swift", ".dart", ".c", ".cpp", ".h", ".sql", ".md", ".yml",
    ".yaml", ".toml", ".json", ".html", ".css", ".scss", ".sh",
}
LANG_BY_EXT = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".go": "Go", ".rs": "Rust", ".java": "Java", ".rb": "Ruby",
    ".php": "PHP", ".cs": "C#", ".kt": "Kotlin", ".swift": "Swift", ".dart": "Dart",
    ".c": "C", ".cpp": "C++", ".sql": "SQL", ".sh": "Shell",
}
CODE_EXT = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".rb", ".php",
    ".cs", ".kt", ".swift", ".dart", ".c", ".cpp", ".h", ".sql",
}
MANIFESTS = {"package.json", "requirements.txt", "pyproject.toml", "go.mod", "Cargo.toml",
             "pom.xml", "build.gradle", "composer.json", "Gemfile", "docker-compose.yml",
             "Dockerfile", "setup.cfg"}
MAX_FILE_BYTES = 400_000
MAX_FILES = 4000


def _walk(root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            full = os.path.join(dirpath, name)
            try:
                if os.path.getsize(full) > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            yield full, os.path.relpath(full, root)


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


def _detect_tests(files: list[str], contents: dict[str, str]) -> dict:
    py_tests = [f for f in files if re.search(r"(^|/)(tests?)/|(^|/)test_.*\.py$|_test\.py$", f)]
    js_tests = [f for f in files if re.search(r"\.(test|spec)\.(t|j)sx?$", f)]
    frameworks = []
    blob = "\n".join(contents.values())
    if py_tests and ("pytest" in blob or not blob):
        frameworks.append("pytest")
    if "from vitest" in blob or "vitest" in blob and js_tests:
        frameworks.append("vitest")
    if "jest" in blob and js_tests:
        frameworks.append("jest")
    if "playwright" in blob:
        frameworks.append("playwright")
    if any(f.endswith("_test.go") for f in files):
        frameworks.append("go test")
    return {
        "frameworks": sorted(set(frameworks)),
        "python_test_files": len(py_tests),
        "js_test_files": len(js_tests),
        "has_tests": bool(py_tests or js_tests),
        "ci": [f for f in files if f.startswith(".github/workflows/")][:10],
    }


def _detect_frameworks(files: list[str], contents: dict[str, str], manifests: dict[str, str] | None = None) -> list[str]:
    """Detect frameworks from *anchored import statements* and manifests only.

    Anchoring matters: prose, docstrings and this very file's signal table would
    otherwise count as usage. We only accept real `import x` / `from x import`
    (Python) or `import ... from "x"` / `require("x")` (JS/TS) lines.
    """
    py_patterns = {
        "FastAPI": r"^\s*(?:from|import)\s+fastapi\b",
        "Flask": r"^\s*(?:from|import)\s+flask\b",
        "Django": r"^\s*(?:from|import)\s+django\b",
        "SQLAlchemy": r"^\s*(?:from|import)\s+sqlalchemy\b",
        "Pydantic": r"^\s*(?:from|import)\s+pydantic\b",
        "LangGraph": r"^\s*(?:from|import)\s+langgraph\b",
        "LangChain": r"^\s*(?:from|import)\s+langchain\b",
        "Celery": r"^\s*(?:from|import)\s+celery\b",
        "Alembic": r"^\s*(?:from|import)\s+alembic\b",
    }
    js_patterns = {
        "React": r"""(?:^\s*import\s+[^;]*from\s+["']react(?:-dom)?["']|require\(\s*["']react(?:-dom)?["']\s*\))""",
        "Vue": r"""(?:from\s+["']vue["']|require\(\s*["']vue["']\s*\))""",
        "Express": r"""(?:from\s+["']express["']|require\(\s*["']express["']\s*\))""",
        "NestJS": r"""from\s+["']@nestjs/""",
        "Prisma": r"""(?:from\s+["']@prisma/client["']|require\(\s*["']@prisma/client["']\s*\))""",
        "Next.js": r"""from\s+["']next(?:/|["'])""",
        "TailwindCSS": r"""@tailwind\s""",
    }
    self_path = "packages/repository_indexer/indexer.py"
    found = set()
    for name, body in contents.items():
        if name.endswith(self_path):
            continue
        if name.endswith(".py"):
            for fw, pat in py_patterns.items():
                if re.search(pat, body, re.M):
                    found.add(fw)
        elif name.endswith((".js", ".jsx", ".ts", ".tsx", ".vue")):
            for fw, pat in js_patterns.items():
                if re.search(pat, body, re.M):
                    found.add(fw)
    manifest_blob = "\n".join((manifests or {}).values())
    if re.search(r'"next"\s*:', manifest_blob):
        found.add("Next.js")
    if re.search(r'"react"\s*:', manifest_blob):
        found.add("React")
    if re.search(r'"express"\s*:', manifest_blob):
        found.add("Express")
    if "tailwindcss" in manifest_blob:
        found.add("TailwindCSS")
    if any(os.path.basename(f).startswith("docker-compose") for f in files):
        found.add("Docker Compose")
    if any(os.path.basename(f) == "Dockerfile" for f in files):
        found.add("Docker")
    return sorted(found)


def _balanced_list(body: str, start: int) -> str:
    depth = 0
    for i in range(start, len(body)):
        if body[i] == "[":
            depth += 1
        elif body[i] == "]":
            depth -= 1
            if depth == 0:
                return body[start + 1 : i]
    return body[start + 1 :]


def _names_from_list(raw: str) -> list[str]:
    names = []
    for item in re.findall(r'"([^"]+)"', raw) + re.findall(r"'([^']+)'", raw):
        name = re.sub(r"\[.*$", "", item)
        name = re.split(r"[<>=!~;\s]", name)[0].strip()
        if name and re.match(r"^[A-Za-z0-9_.\-]+$", name):
            names.append(name)
    return names


def _pyproject_dependencies(body: str) -> list[str]:
    """Collect runtime deps from PEP 621 arrays and optional-dependency groups."""
    deps: set[str] = set()
    for m in re.finditer(r"^\s*dependencies\s*=\s*(\[)", body, re.M):
        deps.update(_names_from_list(_balanced_list(body, m.start(1))))
    for m in re.finditer(r"^\s*[A-Za-z0-9_-]+\s*=\s*(\[)", body, re.M):
        # only arrays that live under an optional-dependencies table
        preceding = body[: m.start()]
        if "[project.optional-dependencies]" in preceding.rsplit("\n[", 1)[-1] or \
                preceding.rstrip().endswith("[project.optional-dependencies]"):
            deps.update(_names_from_list(_balanced_list(body, m.start(1))))
    return sorted(deps)


def _parse_requirements(contents: dict[str, str]) -> list[str]:
    deps: set[str] = set()
    for name, body in contents.items():
        base = os.path.basename(name)
        if base == "requirements.txt":
            for line in body.splitlines():
                line = line.strip()
                if line and not line.startswith("#") and not line.startswith("-"):
                    deps.add(re.sub(r"[=<>!~].*$", "", line).strip())
        elif base == "package.json":
            try:
                pkg = json.loads(body)
            except Exception:
                continue
            for key in ("dependencies", "devDependencies"):
                deps.update(pkg.get(key, {}).keys())
        elif base == "pyproject.toml":
            deps.update(_pyproject_dependencies(body))
        elif base == "go.mod":
            for match in re.finditer(r"^\s*(?:require\s+)?([\w.\-/]+)\s+v\d", body, re.M):
                deps.add(match.group(1))
    return sorted(d for d in deps if d and len(d) < 80)


ROUTE_PATTERNS = [
    ("python-decorator", re.compile(r'@(?:app|router|bp|api)\.(get|post|put|patch|delete)\(\s*["\']([^"\']+)')),
    ("python-route", re.compile(r'@\w+\.route\(\s*["\']([^"\']+)["\'](?:.*methods=\[["\'](\w+))?')),
    ("express", re.compile(r'\b(?:app|router)\.(get|post|put|patch|delete)\(\s*["\'`]([^"\'`]+)')),
    ("fastapi-any", re.compile(r'@\w+\.api_route\(\s*["\']([^"\']+)')),
]


def _discover_routes(files: list[str], contents: dict[str, str], limit: int = 120) -> list[dict]:
    routes = []
    for name in files:
        body = contents.get(name)
        if not body or not name.endswith((".py", ".js", ".ts", ".tsx", ".jsx")):
            continue
        for kind, pattern in ROUTE_PATTERNS:
            for match in pattern.finditer(body):
                groups = [g for g in match.groups() if g]
                if kind in {"python-decorator", "express"}:
                    method, path = groups[0].upper(), groups[1]
                elif kind == "python-route":
                    path, method = groups[0], (groups[1].upper() if len(groups) > 1 else "GET")
                else:
                    method, path = "ANY", groups[0]
                routes.append({"method": method, "path": path, "file": name})
                if len(routes) >= limit:
                    return routes
    seen, unique = set(), []
    for r in routes:
        key = (r["method"], r["path"], r["file"])
        if key not in seen:
            seen.add(key)
            unique.append(r)
    routes = unique

    # Next.js App Router file-based endpoints
    for name in files:
        if re.search(r"app/api/.*/route\.(t|j)sx?$", name):
            routes.append({"method": "ANY", "path": "/" + name.split("app/")[-1].replace("/route.ts", "").replace("/route.js", ""), "file": name})
    return routes[:limit]


def _entrypoints(files: list[str]) -> list[str]:
    names = {"main.py", "app.py", "index.js", "index.ts", "server.py", "manage.py", "main.go", "server.ts", "wsgi.py", "asgi.py"}
    return [f for f in files if os.path.basename(f) in names][:20]


def _risk_signals(contents: dict[str, str]) -> list[dict]:
    signals = []
    checks = [
        ("todo", re.compile(r"\b(TODO|FIXME|HACK|XXX)\b"), "info", "Unresolved TODO/FIXME markers"),
        ("debug-print", re.compile(r"^\s*(print\(|console\.log\()", re.M), "low", "Debug logging left in code"),
        ("sql-string", re.compile(r"execute\(\s*f?[\"'].*(SELECT|INSERT|UPDATE|DELETE)", re.I), "medium", "SQL built via string formatting — verify parameterisation"),
        ("eval", re.compile(r"\b(eval|exec)\("), "medium", "Dynamic code execution"),
        ("secret-ish", re.compile(r"(api[_-]?key|secret|password)\s*[:=]\s*[\"'][^\"']{8,}", re.I), "high", "Possible hardcoded credential"),
        ("debug-mode", re.compile(r"debug\s*=\s*True"), "medium", "Debug mode enabled"),
    ]
    for name, body in contents.items():
        if not name.endswith(tuple(TEXT_EXT)):
            continue
        for code, pattern, severity, message in checks:
            hits = len(pattern.findall(body))
            if hits:
                signals.append({"code": code, "severity": severity, "message": message, "file": name, "hits": hits})
    signals.sort(key=lambda s: {"high": 0, "medium": 1, "low": 2, "info": 3}[s["severity"]])
    return signals[:60]


def _loc(contents: dict[str, str]) -> int:
    return sum(body.count("\n") + 1 for body in contents.values())


def analyse_repo(path: str) -> dict:
    """Full deterministic analysis of a repository on disk."""
    if not os.path.isdir(path):
        return {"error": f"path not found: {path}"}

    files: list[str] = []
    contents: dict[str, str] = {}
    for full, rel in _walk(path):
        if len(files) >= MAX_FILES:
            break
        files.append(rel)
        if os.path.splitext(rel)[1].lower() in TEXT_EXT or os.path.basename(rel) in MANIFESTS:
            contents[rel] = _read(full)

    lang_counts: Counter = Counter()
    for f in files:
        lang = LANG_BY_EXT.get(os.path.splitext(f)[1].lower())
        if lang:
            lang_counts[lang] += 1
    languages = [{"language": lang, "files": n} for lang, n in lang_counts.most_common()]
    source = {f: b for f, b in contents.items() if os.path.splitext(f)[1].lower() in CODE_EXT}
    manifests = {f: b for f, b in contents.items() if os.path.basename(f) in MANIFESTS}
    tests = _detect_tests(files, source)
    frameworks = _detect_frameworks(files, source, manifests)
    routes = _discover_routes(files, contents)
    entry = _entrypoints(files)
    risks = _risk_signals(contents)

    lang_summary = ", ".join(f"{l['language']} ({l['files']})" for l in languages[:5]) or "unknown"
    summary = (
        f"{len(files)} files, {_loc(contents):,} LOC. Languages: {lang_summary}. "
        f"Frameworks: {', '.join(frameworks) or 'none detected'}. "
        f"{len(routes)} HTTP routes, {len(entry)} entrypoints. "
        f"Tests: {', '.join(tests['frameworks']) or 'none'} ({tests['python_test_files'] + tests['js_test_files']} files)."
    )

    return {
        "path": path,
        "file_count": len(files),
        "loc": _loc(contents),
        "languages": languages,
        "primary_language": languages[0]["language"] if languages else "unknown",
        "frameworks": frameworks,
        "dependencies": _parse_requirements(contents),
        "entrypoints": entry,
        "routes": routes,
        "tests": tests,
        "risk_signals": risks,
        "summary": summary,
        "files": files[:500],
        "largest_files": sorted(files, key=lambda f: len(contents.get(f, "")), reverse=True)[:10],
    }


def build_context(analysis: dict, max_chars: int = 6000) -> str:
    """Compact grounding context for LLM prompts."""
    if not analysis or "error" in analysis:
        return "No repository analysis available."
    parts = [
        "REPOSITORY ANALYSIS (deterministic, trusted):",
        analysis.get("summary", ""),
        f"Primary language: {analysis.get('primary_language')}",
        f"Entrypoints: {', '.join(analysis.get('entrypoints', [])[:8]) or 'n/a'}",
        "Key dependencies: " + ", ".join(analysis.get("dependencies", [])[:30]),
        "HTTP routes:",
    ]
    for r in analysis.get("routes", [])[:40]:
        parts.append(f"  {r['method']} {r['path']}  ({r['file']})")
    if analysis.get("risk_signals"):
        parts.append("Risk signals:")
        for s in analysis["risk_signals"][:12]:
            parts.append(f"  [{s['severity']}] {s['message']} — {s['file']}")
    text = "\n".join(parts)
    return text[:max_chars]


def files_with_ext(analysis: dict, ext: str, limit: int = 100) -> list[str]:
    return [f for f in analysis.get("files", []) if f.endswith(ext)][:limit]
