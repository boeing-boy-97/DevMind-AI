from execution.sandbox.sandbox import run_in_sandbox
def run_pytest(cwd: str): return run_in_sandbox(["pytest","-q"], cwd=cwd)
def run_npm_test(cwd: str): return run_in_sandbox(["npm","test"], cwd=cwd)
