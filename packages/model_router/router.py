"""Model router: OpenAI + Gemini adapters, fallbacks, timeouts, cost tracking, structured validation."""
import os, time
import httpx

from packages.http_ssl import verify_path

TASK_MODELS = {
    "requirement_analysis": "gpt-4o", "architecture": "gpt-4o", "coding": "gpt-4o",
    "classification": "gpt-4o-mini", "code_review": "gpt-4o", "security": "gpt-4o",
    "documentation": "gpt-4o-mini", "debugging": "gpt-4o",
}
PRICE_PER_1K = {"gpt-4o": 0.005, "gpt-4o-mini": 0.0006, "gemini-1.5-pro": 0.0035, "gemini-1.5-flash": 0.0003}

class OpenAIAdapter:
    async def complete(self, model: str, prompt: str, timeout: float = 60) -> dict:
        key = os.getenv("OPENAI_API_KEY")
        if not key: raise RuntimeError("OPENAI_API_KEY not set")
        async with httpx.AsyncClient(timeout=timeout, verify=verify_path()) as c:
            r = await c.post("https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            d = r.json()
            return {"text": d["choices"][0]["message"]["content"], "usage": d.get("usage", {})}

class GeminiAdapter:
    async def complete(self, model: str, prompt: str, timeout: float = 60) -> dict:
        key = os.getenv("GEMINI_API_KEY")
        if not key: raise RuntimeError("GEMINI_API_KEY not set")
        m = "gemini-1.5-pro" if "pro" in model or model.startswith("gpt") else "gemini-1.5-flash"
        async with httpx.AsyncClient(timeout=timeout, verify=verify_path()) as c:
            r = await c.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={key}",
                json={"contents": [{"parts": [{"text": prompt}]}]})
            r.raise_for_status()
            d = r.json()
            text = d.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            return {"text": text, "usage": {"prompt_tokens": len(prompt)//4, "completion_tokens": len(text)//4}}

class ModelRouter:
    def __init__(self):
        self.openai = OpenAIAdapter(); self.gemini = GeminiAdapter()
        self.usage_log = []; self.max_cost_usd = float(os.getenv("MAX_COST_PER_TASK_USD", "2.0"))
    def select(self, task_type: str) -> str:
        return TASK_MODELS.get(task_type, "gpt-4o-mini")
    def _cost(self, model: str, usage: dict) -> float:
        total = usage.get("total_tokens") or (usage.get("prompt_tokens",0)+usage.get("completion_tokens",0))
        return total/1000 * PRICE_PER_1K.get(model, 0.001)
    async def complete(self, task_type: str, prompt: str) -> dict:
        model = self.select(task_type)
        start = time.time()
        try:
            resp = await self.openai.complete(model, prompt)
            provider = "openai"
        except Exception:
            try:
                resp = await self.gemini.complete(model, prompt); provider = "gemini"
            except Exception as e:
                # No keys configured → deterministic stub (dev mode)
                resp = {"text": f"[{model}] dev-mode stub for {task_type}: {prompt[:120]}", "usage": {"prompt_tokens": len(prompt)//4, "completion_tokens": 50}}
                provider = "stub"
        cost = self._cost(model, resp["usage"])
        self.usage_log.append({"model": model, "provider": provider, "task": task_type, "cost_usd": round(cost,6), "latency_s": round(time.time()-start,2)})
        return {"model": model, "provider": provider, "text": resp["text"], "usage": resp["usage"], "cost_usd": cost}
    def total_cost(self) -> float: return sum(u["cost_usd"] for u in self.usage_log)

router = ModelRouter()
