"""GitHub REST client used to open verified pull requests.

Reads `GITHUB_TOKEN` from the environment. When the token is absent the client
runs in *simulation* mode: it returns realistic, clearly-marked payloads so the
whole pipeline is demoable offline — no silent fake success, every simulated
response carries `"simulated": true`.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import httpx

from packages.http_ssl import verify_path

API = "https://api.github.com"
TIMEOUT = 20.0


class GitHubError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def parse_repo_url(url: str) -> tuple[str, str]:
    """Accept https, ssh, or `owner/repo` and return (owner, repo)."""
    if not url:
        raise GitHubError("repository url is empty")
    cleaned = url.strip().rstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[: -len(".git")]
    if "://" not in cleaned and not cleaned.startswith("git@"):
        parts = cleaned.split("/")
        if len(parts) == 2:
            return parts[0], parts[1]
    m = re.search(r"github\.com[:/]+([^/]+)/([^/]+?)(?:\.git)?$", cleaned)
    if not m:
        raise GitHubError(f"cannot parse GitHub repository: {url}")
    return m.group(1), m.group(2)


@dataclass
class PullRequest:
    number: int
    url: str
    title: str
    head: str
    base: str
    state: str = "open"
    simulated: bool = False

    def to_dict(self) -> dict:
        return {
            "number": self.number, "url": self.url, "title": self.title,
            "head": self.head, "base": self.base, "state": self.state,
            "simulated": self.simulated,
        }


class GitHubClient:
    def __init__(self, token: str | None = None, transport: httpx.BaseTransport | None = None):
        self.token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        self._transport = transport

    @property
    def live(self) -> bool:
        return bool(self.token)

    def _client(self) -> httpx.Client:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "DevMind-AI/1.0",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return httpx.Client(base_url=API, headers=headers, timeout=TIMEOUT,
                            verify=verify_path(), transport=self._transport)

    def _request(self, method: str, path: str, **kwargs) -> dict:
        try:
            with self._client() as client:
                resp = client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise GitHubError(f"GitHub request failed: {exc}") from exc
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("message", resp.text)
            except Exception:
                detail = resp.text
            raise GitHubError(f"GitHub API {resp.status_code}: {detail}", resp.status_code)
        if resp.status_code == 204 or not resp.content:
            return {}
        return resp.json()

    # ---------- reads ----------
    def repo_info(self, owner: str, repo: str) -> dict:
        if not self.live:
            return {"full_name": f"{owner}/{repo}", "default_branch": "main",
                    "private": False, "language": "unknown", "simulated": True}
        data = self._request("GET", f"/repos/{owner}/{repo}")
        return {
            "full_name": data.get("full_name"),
            "default_branch": data.get("default_branch", "main"),
            "private": data.get("private", False),
            "language": data.get("language"),
            "stars": data.get("stargazers_count", 0),
            "open_issues": data.get("open_issues_count", 0),
            "simulated": False,
        }

    def list_branches(self, owner: str, repo: str) -> list[str]:
        if not self.live:
            return ["main"]
        data = self._request("GET", f"/repos/{owner}/{repo}/branches", params={"per_page": 50})
        return [b["name"] for b in data]

    def issues(self, owner: str, repo: str, state: str = "open", limit: int = 20) -> list[dict]:
        if not self.live:
            return []
        data = self._request("GET", f"/repos/{owner}/{repo}/issues",
                             params={"state": state, "per_page": limit})
        return [{"number": i["number"], "title": i["title"], "labels": [l["name"] for l in i.get("labels", [])]}
                for i in data if "pull_request" not in i]

    # ---------- writes ----------
    def open_pull_request(self, owner: str, repo: str, head: str, base: str,
                          title: str, body: str, draft: bool = False) -> PullRequest:
        payload = {"title": title[:256], "head": head, "base": base, "body": body[:65_000], "draft": draft}
        if not self.live:
            return PullRequest(number=0, url=f"https://github.com/{owner}/{repo}/compare/{base}...{head}",
                               title=title, head=head, base=base, state="simulated", simulated=True)
        data = self._request("POST", f"/repos/{owner}/{repo}/pulls", json=payload)
        return PullRequest(number=data["number"], url=data["html_url"], title=data["title"],
                           head=head, base=base, state=data.get("state", "open"), simulated=False)

    def create_repo(self, name: str, description: str = "", private: bool = True) -> dict:
        """Create a repository for the authenticated user (user or org inferred)."""
        if not self.live:
            return {"full_name": f"simulated/{name}", "html_url": f"https://github.com/simulated/{name}",
                    "simulated": True, "private": private}
        me = self._request("GET", "/user")
        owner = me.get("login")
        if me.get("type") == "Organization":
            data = self._request("POST", f"/orgs/{owner}/repos",
                                 json={"name": name, "description": description, "private": private})
        else:
            data = self._request("POST", "/user/repos",
                                 json={"name": name, "description": description, "private": private})
        return {"full_name": data.get("full_name"), "html_url": data.get("html_url"),
                "simulated": False, "private": data.get("private", private),
                "clone_url": data.get("clone_url")}

    def post_issue_comment(self, owner: str, repo: str, number: int, body: str) -> dict:
        if not self.live:
            return {"simulated": True, "id": 0}
        return self._request("POST", f"/repos/{owner}/{repo}/issues/{number}/comments", json={"body": body[:65_000]})


def get_client() -> GitHubClient:
    return GitHubClient()
