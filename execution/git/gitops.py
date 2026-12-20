"""Git ops: isolated branches/worktrees per agent."""
import subprocess
def branch_name(workflow_id: str, agent: str) -> str:
    return f"devmind/{workflow_id}/agent/{agent}"
def create_branch(repo: str, branch: str):
    subprocess.run(["git","checkout","-b",branch], cwd=repo, capture_output=True)
