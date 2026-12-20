from packages.knowledge.store import build_body, search, summarize_run, tokenize


def test_tokenize_drops_stopwords():
    assert "the" not in tokenize("the invoice and the customer")
    assert "invoice" in tokenize("Invoice handling")


def test_search_ranks_title_and_coverage():
    entries = [
        {"id": "a", "title": "Invoice App security review", "summary": "fixed sql injection",
         "body": "", "tags": ["security"], "created_at": 3},
        {"id": "b", "title": "Billing notes", "summary": "stripe plan", "body": "",
         "tags": [], "created_at": 2},
        {"id": "c", "title": "Invoice report", "summary": "invoice tests pass", "body": "",
         "tags": [], "created_at": 1},
    ]
    ranked = [e["id"] for e in search(entries, "invoice")]
    assert set(ranked) == {"a", "c"} and "b" not in ranked
    assert search(entries, "invoice injection")[0]["id"] == "a"
    assert search(entries, "nonexistentterm") == []


def test_empty_query_returns_recent_first():
    entries = [{"id": "old", "title": "x", "created_at": 1},
               {"id": "new", "title": "y", "created_at": 5}]
    assert [e["id"] for e in search(entries, "")] == ["new", "old"]


def test_kind_filter():
    entries = [{"id": "r", "kind": "report", "title": "deploy", "created_at": 1},
               {"id": "d", "kind": "decision", "title": "deploy", "created_at": 2}]
    assert [e["id"] for e in search(entries, "deploy", kind="decision")] == ["d"]


def test_summarize_run_builds_searchable_record():
    report = {"name": "Invoice App", "status": "COMPLETED",
              "verification": {"tests": {"passed": 6, "failed": 0},
                               "security": {"score": 100, "counts": {}}},
              "spec": {"features": ["auth", "crud"]}}
    title, summary, tags = summarize_run("build", report)
    assert "Invoice App" in title and "COMPLETED" in title
    assert "6 tests" in summary
    assert "auth" in tags and "build" in tags


def test_build_body_flattens_nested_content():
    body = build_body("Title", "Summary", {"a": "alpha", "b": ["beta", "gamma"],
                                            "c": {"d": "delta"}})
    for token in ("Title", "Summary", "alpha", "beta", "delta"):
        assert token in body
