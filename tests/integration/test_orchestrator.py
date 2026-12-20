import asyncio
from agents.orchestrator.orchestrator import orchestrator
def test_orchestrator_runs():
    r = asyncio.run(orchestrator.execute("p1","Build a todo app"))
    assert r["status"] == "COMPLETED"
