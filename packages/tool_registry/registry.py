"""Tool registry: narrow per-task grants enforced by orchestrator."""
TOOLS = {
    "read_file": {"level": 1}, "write_file": {"level": 1}, "run_tests": {"level": 1},
    "git_branch": {"level": 1}, "git_commit": {"level": 1}, "create_pr": {"level": 2},
    "install_dep": {"level": 2}, "deploy_prod": {"level": 3}, "delete_data": {"level": 3},
}
def allowed(tool: str, granted: list) -> bool:
    return tool in granted
