import httpx
import pytest
from packages.github_client.github_client import GitHubClient, GitHubError, parse_repo_url


def test_parse_forms():
    assert parse_repo_url("https://github.com/o/r.git") == ("o", "r")
    assert parse_repo_url("git@github.com:o/r.git") == ("o", "r")
    assert parse_repo_url("o/r") == ("o", "r")
    with pytest.raises(GitHubError):
        parse_repo_url("not a repo")


def test_simulation_when_no_token(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    client = GitHubClient()
    assert client.live is False
    pr = client.open_pull_request("o", "r", "head", "main", "title", "body")
    assert pr.simulated is True and pr.state == "simulated"


def test_live_pr_creation_uses_api():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST" and request.url.path == "/repos/o/r/pulls"
        return httpx.Response(201, json={"number": 7, "html_url": "https://github.com/o/r/pull/7", "title": "T"})

    client = GitHubClient(token="t", transport=httpx.MockTransport(handler))
    pr = client.open_pull_request("o", "r", "head", "main", "T", "body")
    assert pr.number == 7 and pr.simulated is False


def test_api_errors_are_surfaced():
    def handler(request):
        return httpx.Response(404, json={"message": "Not Found"})

    client = GitHubClient(token="t", transport=httpx.MockTransport(handler))
    with pytest.raises(GitHubError) as exc:
        client.repo_info("o", "missing")
    assert exc.value.status == 404
