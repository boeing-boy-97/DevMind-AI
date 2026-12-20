"""Parse stack traces / test failures into structured root-cause input."""
from __future__ import annotations

import re

PY_FRAME = re.compile(r'File "([^"]+)", line (\d+), in (\S+)')
PY_ERROR = re.compile(r"^(\w+(?:Error|Exception)): (.*)$", re.M)
JS_FRAME = re.compile(r"at (?:\S+ \()?([^\s():]+):(\d+):(\d+)\)?")
TS_ERROR = re.compile(r"^(?:TypeError|ReferenceError|SyntaxError|Error|AssertionError): (.*)$", re.M)
ASSERT = re.compile(r"(AssertionError|assert .*==|expected .* but got .*)", re.I)


def parse_trace(text: str) -> dict:
    text = text or ""
    frames = [{"file": f, "line": int(n), "function": fn} for f, n, fn in PY_FRAME.findall(text)]
    for f, n, _c in JS_FRAME.findall(text):
        frames.append({"file": f, "line": int(n), "function": ""})
    deduped, seen = [], set()
    for f in frames:
        key = (f["file"], f["line"])
        if key not in seen:
            seen.add(key)
            deduped.append(f)

    errors = PY_ERROR.findall(text) or [(m.group(0).split(":")[0], m.group(1)) for m in TS_ERROR.finditer(text)]
    error_type = errors[0][0] if errors else ("AssertionError" if ASSERT.search(text) else "UnknownError")
    message = errors[0][1].strip()[:500] if errors else _first_assert(text)

    suspects = [f for f in deduped if not any(s in f["file"] for s in ("site-packages", "node_modules", "lib/python"))]
    return {
        "error_type": error_type,
        "message": message,
        "frames": deduped[:15],
        "suspect_file": suspects[0]["file"] if suspects else (deduped[0]["file"] if deduped else None),
        "suspect_line": suspects[0]["line"] if suspects else (deduped[0]["line"] if deduped else None),
        "is_assertion": bool(ASSERT.search(text)),
        "excerpt": text[-2500:],
    }


def _first_assert(text: str) -> str:
    for line in text.splitlines():
        if "assert" in line.lower() and len(line.strip()) > 8:
            return line.strip()[:300]
    return "no explicit error message"
