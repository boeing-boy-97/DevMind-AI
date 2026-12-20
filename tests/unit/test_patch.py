from packages.quality.patch import (
    apply_patches, apply_unified_diff, looks_like_diff, normalize_patches, summarise,
)


def test_normalizes_shapes():
    assert normalize_patches({"patches": [{"file": "a.py", "find": "x", "replace": "y"}]}) == [
        {"file": "a.py", "find": "x", "replace": "y"}]
    assert normalize_patches([{"path": "b.py", "old": "1", "new": "2"}]) == [
        {"file": "b.py", "find": "1", "replace": "2"}]
    assert normalize_patches({"patch": {"file": "c.py", "search": "a", "replacement": "b"}})[0]["file"] == "c.py"
    assert normalize_patches({"patches": [{"file": "a.py", "find": "x", "replace": "x"}]}) == []
    assert normalize_patches("garbage") == []


def test_applies_only_unambiguous_anchor(tmp_path):
    (tmp_path / "a.py").write_text("value = 1\n")
    assert apply_patches(str(tmp_path), [{"file": "a.py", "find": "value = 1", "replace": "value = 2"}])[0]["ok"]
    assert (tmp_path / "a.py").read_text() == "value = 2\n"

    (tmp_path / "b.py").write_text("x\nx\n")
    result = apply_patches(str(tmp_path), [{"file": "b.py", "find": "x", "replace": "y"}])[0]
    assert result["ok"] is False and "ambiguous" in result["reason"]


def test_rejects_syntax_breaking_python_patch(tmp_path):
    (tmp_path / "a.py").write_text("def f():\n    return 1\n")
    result = apply_patches(str(tmp_path), [{"file": "a.py", "find": "return 1", "replace": "return ("}])[0]
    assert result["ok"] is False and "syntax" in result["reason"]
    assert (tmp_path / "a.py").read_text() == "def f():\n    return 1\n"


def test_rejects_missing_file_and_traversal(tmp_path):
    assert apply_patches(str(tmp_path), [{"file": "nope.py", "find": "a", "replace": "b"}])[0]["ok"] is False
    escape = apply_patches(str(tmp_path), [{"file": "../x.py", "find": "a", "replace": "b"}])[0]
    assert escape["ok"] is False


def test_summarise():
    s = summarise([{"file": "a.py", "ok": True}, {"file": "b.py", "ok": False, "reason": "nope"}])
    assert s == {"applied": 1, "rejected": 1, "files": ["a.py"], "errors": ["b.py: nope"]}


def test_unified_diff_application(tmp_path):
    (tmp_path / "a.txt").write_text("hello\n")
    diff = "--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-hello\n+goodbye\n"
    assert looks_like_diff(diff)
    result = apply_unified_diff(str(tmp_path), diff)
    assert result["ok"] is True
    assert (tmp_path / "a.txt").read_text().strip() == "goodbye"
    assert looks_like_diff("just some text") is False
