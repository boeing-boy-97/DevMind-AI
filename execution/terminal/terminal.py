from execution.sandbox.sandbox import run_in_sandbox
def exec_cmd(cmd: list, cwd: str = None): return run_in_sandbox(cmd, cwd=cwd)
