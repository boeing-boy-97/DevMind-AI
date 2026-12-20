"""Base agent: system instructions, model selection, tool perms, token/time budgets, retries, logging."""
import time
from packages.model_router.router import router
from packages.contracts.schemas import AgentTask, AgentResult
class BaseAgent:
    name = "base"; role = "general"; system_prompt = "You are a DevMind AI engineering agent."
    token_budget = 8000; time_limit_s = 300; max_retries = 3
    async def run(self, task: AgentTask) -> AgentResult:
        start = time.time()
        try:
            resp = await router.complete(self.role, f"{self.system_prompt}\nObjective: {task.objective}")
            return AgentResult(status="completed", summary=resp["text"], evidence=[f"model={resp['model']}"])
        except Exception as e:
            return AgentResult(status="failed", summary=str(e), errors=[str(e)])
