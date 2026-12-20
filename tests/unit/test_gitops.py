import subprocess
import pytest
from execution.git import gitops


@pytest.fixture()
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    (path / "README.md").write_text("hello\n")
    gitops.commit_all(str(path), "init")
    return str(path)


def test_worktree_is_isolated_per_agent(repo):
    wt = gitops.create_worktree(repo, "wf123", "backend")
    assert wt["branch"] == "devmind/wf123/agent/backend"
    (open(f"{wt['path']}/new.py", "w")).write("print(1)\n")
    assert gitops.changed_files(wt["path"])
    commit = gitops.commit_all(wt["path"], "agent commit")
    assert commit["committed"] and commit["sha"]
    assert gitops.changed_files(repo) == []  # main worktree untouched


def test_branch_name_is_slugged():
    assert gitops.branch_name("wf id/1", "code review") == "devmind/wf-id-1/agent/code-review"
