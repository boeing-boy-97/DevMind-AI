"""Deterministic static security scanner.

Rule-based and dependency-free so it runs inside the sandbox on any repo.
Findings carry severity, file, line, evidence and remediation. This is the
factual half of the Security Center — the LLM adds narrative on top, it never
invents findings.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, asdict

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next",
             "coverage", "target", ".devmind-venv", "site-packages", ".tox", ".mypy_cache"}
# The scanner's own rule table necessarily contains the patterns it looks for.
SKIP_FILES = {"security_scanner.py"}

# Test fixtures intentionally contain fake credentials and injection vectors.
# They are reported, but demoted so real production findings stay actionable.
TEST_PATH_RE = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*$|_test\.[a-z]+$|\.(test|spec)\.[jt]sx?$")
DEMOTION = {"critical": "medium", "high": "low", "medium": "info", "low": "info", "info": "info"}
IGNORE_RE = re.compile(r"devmind:\s*ignore(?:\s+(SEC\d+))?", re.I)
CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rb", ".php", ".java", ".env", ".yml", ".yaml", ".json", ".sh", ".sql"}
SEVERITY_WEIGHT = {"critical": 40, "high": 20, "medium": 8, "low": 2, "info": 0}


@dataclass
class Finding:
    rule: str
    severity: str
    title: str
    file: str
    line: int
    evidence: str
    remediation: str

    def to_dict(self) -> dict:
        return asdict(self)


RULES: list[tuple[str, str, str, re.Pattern, str]] = [
    ("SEC001", "critical", "Private key committed",
     re.compile(r"-----BEGIN (RSA|OPENSSH|EC|PGP|DSA) PRIVATE KEY-----"),
     "Remove the key from history and rotate it immediately."),
    ("SEC002", "critical", "AWS access key",
     re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
     "Revoke the key in IAM and move to env/secret manager."),
    ("SEC003", "critical", "Live Stripe secret key",
     re.compile(r"\bsk_live_[0-9a-zA-Z]{20,}\b"),
     "Rotate in Stripe dashboard; never commit live keys."),
    ("SEC004", "high", "Hardcoded credential",
     re.compile(r"(?i)\b(api[_-]?key|secret|password|passwd|token)\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']"),
     "Load from env vars or a secret manager; add to .gitignore."),
    ("SEC005", "high", "JWT signing secret in code",
     re.compile(r"(?i)jwt.*(secret|key)\s*[:=]\s*[\"'][^\"']{6,}[\"']"),
     "Use a high-entropy secret from the environment."),
    ("SEC101", "high", "SQL query built with string formatting",
     re.compile(r"(?i)execute\(\s*f[\"'].*\b(select|insert|update|delete)\b|\.query\(\s*[\"'].*\+\s*\w+"),
     "Use parameterised queries / ORM bindings."),
    ("SEC102", "high", "Command injection risk",
     re.compile(r"""(?ix)
        shell\s*=\s*True
        | (?:os\.system|os\.popen|subprocess\.\w+)\(\s*(?:f["']|\w[\w.]*\s*\+|["'][^"']*["']\s*\+)
     """),
     "Avoid shell=True and string-built commands; pass argument lists and validate input."),
    ("SEC103", "medium", "Dynamic code execution",
     re.compile(r"\b(eval|exec)\s*\("),
     "Remove eval/exec; parse data instead of executing it."),
    ("SEC104", "medium", "Weak hash for passwords",
     re.compile(r"(?i)(md5|sha1)\(.*pass|password.*(md5|sha1)"),
     "Use bcrypt/argon2/scrypt for password storage."),
    ("SEC105", "medium", "TLS verification disabled",
     re.compile(r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false"),
     "Never disable certificate verification."),
    ("SEC106", "medium", "Permissive CORS",
     re.compile(r"allow_origins\s*=\s*\[\s*[\"']\*[\"']\s*\]|Access-Control-Allow-Origin[\"']?\s*[:,]\s*[\"']\*"),
     "Restrict origins to known frontends."),
    ("SEC107", "medium", "Debug mode enabled",
     re.compile(r"\bdebug\s*=\s*True\b"),
     "Disable debug in production; it leaks stack traces."),
    ("SEC108", "low", "Broad exception suppression",
     re.compile(r"except\s+(Exception|BaseException)?\s*:\s*(pass|\.\.\.)"),
     "Log and handle specific exceptions."),
    ("SEC109", "low", "Insecure file permissions",
     re.compile(r"chmod\s*\(?[^)\n]*0o?777"),
     "Use least-privilege permissions (0o600/0o700)."),
]


def scan_text(text: str, filename: str) -> list[Finding]:
    findings = []
    lines = text.splitlines()
    in_tests = bool(TEST_PATH_RE.search(filename))
    for rule, severity, title, pattern, remediation in RULES:
        for match in pattern.finditer(text):
            line_no = text[: match.start()].count("\n") + 1
            line_text = lines[line_no - 1] if line_no - 1 < len(lines) else ""
            prev_text = lines[line_no - 2] if line_no >= 2 else ""
            ignore = IGNORE_RE.search(line_text) or IGNORE_RE.search(prev_text)
            if ignore and (not ignore.group(1) or ignore.group(1).upper() == rule):
                continue
            snippet = match.group(0).strip().replace("\n", " ")[:140]
            effective = DEMOTION[severity] if in_tests else severity
            findings.append(Finding(rule, effective, title, filename, line_no, _redact(snippet), remediation))
    return findings


def _redact(snippet: str) -> str:
    """Never echo a live secret back to the UI."""
    return re.sub(r"([\"'])([^\"']{6,})([\"'])", lambda m: f"{m.group(1)}{m.group(2)[:3]}…REDACTED{m.group(3)}", snippet)


def scan_path(path: str, max_files: int = 2000, max_bytes: int = 500_000) -> dict:
    findings: list[Finding] = []
    scanned = 0
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            findings += scan_text(fh.read(), os.path.basename(path))
        scanned = 1
    else:
        for root, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for name in files:
                if scanned >= max_files:
                    break
                if os.path.splitext(name)[1].lower() not in CODE_EXT or name in SKIP_FILES:
                    continue
                full = os.path.join(root, name)
                try:
                    if os.path.getsize(full) > max_bytes:
                        continue
                    with open(full, "r", encoding="utf-8", errors="ignore") as fh:
                        body = fh.read()
                except OSError:
                    continue
                scanned += 1
                findings += scan_text(body, os.path.relpath(full, path))

    counts = {s: sum(1 for f in findings if f.severity == s) for s in ("critical", "high", "medium", "low", "info")}
    penalty = sum(SEVERITY_WEIGHT[f.severity] for f in findings if f.severity != "info")
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 55 else "D" if score >= 35 else "F"
    findings.sort(key=lambda f: list(SEVERITY_WEIGHT).index(f.severity))
    return {
        "files_scanned": scanned,
        "findings": [f.to_dict() for f in findings[:200]],
        "counts": counts,
        "score": score,
        "grade": grade,
        "passed": counts["critical"] == 0 and counts["high"] == 0,
        "summary": f"{len(findings)} findings (critical {counts['critical']}, high {counts['high']}, medium {counts['medium']}). Score {score}/100 ({grade}).",
    }
