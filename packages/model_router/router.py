"""Model router: provider selection, fallbacks, timeouts, cost tracking."""
import os
from typing import Optional
TASK_MODELS = {
    "requirement_analysis": "gpt-4o", "architecture": "gpt-4o", "coding": "gpt-4o",
    "classification": "gpt-4o-mini", "code_review": "gpt-4o", "security": "gpt-4o",
    "documentation": "gpt-4o-mini", "debugging": "gpt-4o",
}
class ModelRouter:
    def __init__(self):
        self.providers = {"openai": bool(os.getenv("OPENAI_API_KEY")), "gemini": bool(os.getenv("GEMINI_API_KEY"))}
        self.usage = []
    def select(self, task_type: str) -> str:
        return TASK_MODELS.get(task_type, "gpt-4o-mini")
    async def complete(self, task_type: str, prompt: str) -> dict:
        model = self.select(task_type)
        # Adapter stub: real OpenAI/Gemini calls go here; never expose keys to frontend.
        self.usage.append({"model": model, "task": task_type, "prompt_len": len(prompt)})
        return {"model": model, "text": f"[{model}] stub response for {task_type}", "usage": {"prompt_tokens": len(prompt)//4, "completion_tokens": 50}}
router = ModelRouter()
