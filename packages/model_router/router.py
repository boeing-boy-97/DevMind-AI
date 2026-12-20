"""Model router: OpenAI + Gemini adapters, fallbacks, telemetry, cost tracking.

Every call produces one structured :class:`CallRecord` — provider, model,
tokens, cost, latency and outcome — which is:

* kept in a bounded in-memory ring (cheap summaries, no unbounded growth)
* handed to a **sink** (the API installs one that persists to the database and
  publishes an ``llm.call`` event)

A misbehaving sink must never break routing, so sink errors are swallowed.

Dev mode has no keys: the deterministic stub answers and is explicitly billed at
**$0.00**, so cost figures are never inflated by fake work.
"""
from __future__ import annotations

import os
import time
import uuid
from collections import deque
from typing import Callable

import httpx

from packages.http_ssl import verify_path

TASK_MODELS = {
    "requirement_analysis": "gpt-4o",
    "architecture": "gpt-4o",
    "coding": "gpt-4o",
    "classification": "gpt-4o-mini",
    "code_review": "gpt-4o",
    "security": "gpt-4o",
    "documentation": "gpt-4o-mini",
    "debugging": "gpt-4o",
    "general": "gpt-4o-mini",
}
PRICE_PER_1K = {
    "gpt-4o": 0.005, "gpt-4o-mini": 0.0006,
    "gemini-1.5-pro": 0.0035, "gemini-1.5-flash": 0.0003,
    "stub": 0.0,
}
FALLBACK_MODEL = {"gpt-4o": "gemini-1.5-pro", "gpt-4o-mini": "gemini-1.5-flash"}


class OpenAIAdapter:
    provider = "openai"

    async def complete(self, model: str, prompt: str, timeout: float = 60) -> dict:
        key = os.getenv("OPENAI_API_KEY")
        if not key:
            raise RuntimeError("OPENAI_API_KEY not set")
        async with httpx.AsyncClient(timeout=timeout, verify=verify_path()) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "messages": [{"role": "user", "content": prompt}]})
            response.raise_for_status()
            data = response.json()
            return {"text": data["choices"][0]["message"]["content"],
                    "usage": data.get("usage", {})}


class GeminiAdapter:
    provider = "gemini"

    async def complete(self, model: str, prompt: str, timeout: float = 60) -> dict:
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY not set")
        target = FALLBACK_MODEL.get(model) or (
            "gemini-1.5-pro" if "pro" in model else "gemini-1.5-flash")
        async with httpx.AsyncClient(timeout=timeout, verify=verify_path()) as client:
            response = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{target}:generateContent",
                params={"key": key},
                json={"contents": [{"parts": [{"text": prompt}]}]})
            response.raise_for_status()
            data = response.json()
            text = (data.get("candidates", [{}])[0].get("content", {})
                    .get("parts", [{}])[0].get("text", ""))
            usage = data.get("usageMetadata", {})
            return {"text": text, "usage": {
                "prompt_tokens": usage.get("promptTokenCount", len(prompt) // 4),
                "completion_tokens": usage.get("candidatesTokenCount", len(text) // 4),
            }}


class StubAdapter:
    """Deterministic offline adapter. Billed at zero, and marked as such."""
    provider = "stub"

    async def complete(self, model: str, prompt: str, timeout: float = 60) -> dict:
        text = f"[{model}] dev-mode stub for {prompt[:120].strip()}"
        return {"text": text, "usage": {"prompt_tokens": len(prompt) // 4,
                                        "completion_tokens": len(text) // 4}}


class ModelRouter:
    def __init__(self, max_cost_usd: float | None = None, history: int = 500):
        self.openai = OpenAIAdapter()
        self.gemini = GeminiAdapter()
        self.stub = StubAdapter()
        self.history: deque = deque(maxlen=history)
        self.max_cost_usd = max_cost_usd if max_cost_usd is not None else float(
            os.getenv("MAX_COST_PER_TASK_USD", "2.0"))
        self._sink: Callable[[dict], None] | None = None

    # ------------------------------------------------------------- config
    def set_sink(self, sink: Callable[[dict], None] | None) -> None:
        self._sink = sink

    @property
    def usage_log(self) -> list[dict]:
        """Backwards-compatible view of the call history."""
        return list(self.history)

    def select(self, task_type: str) -> str:
        return TASK_MODELS.get(task_type, "gpt-4o-mini")

    # --------------------------------------------------------------- call
    def _cost(self, model: str, provider: str, usage: dict) -> float:
        if provider == "stub":
            return 0.0
        total = usage.get("total_tokens") or (
            usage.get("prompt_tokens", 0) + usage.get("completion_tokens", 0))
        return round(total / 1000 * PRICE_PER_1K.get(model, 0.001), 6)

    async def complete(self, task_type: str, prompt: str,
                       context: dict | None = None) -> dict:
        model = self.select(task_type)
        started = time.time()
        attempts: list[str] = []
        errors: list[str] = []
        resp: dict | None = None
        provider = "stub"

        for adapter, candidate_model in (
            (self.openai, model),
            (self.gemini, FALLBACK_MODEL.get(model, "gemini-1.5-flash")),
            (self.stub, "stub"),
        ):
            attempts.append(adapter.provider)
            try:
                resp = await adapter.complete(candidate_model, prompt)
                provider = adapter.provider
                if provider != "stub":
                    model = candidate_model
                break
            except Exception as exc:  # noqa: BLE001 - recorded, then fallback
                errors.append(f"{adapter.provider}: {exc}")

        if resp is None:  # pragma: no cover - stub cannot fail
            raise RuntimeError("all model adapters failed: " + "; ".join(errors))

        usage = resp.get("usage", {}) or {}
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        total_tokens = usage.get("total_tokens") or prompt_tokens + completion_tokens
        cost = self._cost(model, provider, usage)
        latency_ms = int((time.time() - started) * 1000)

        record = {
            "id": uuid.uuid4().hex[:12],
            "ts": time.time(),
            "task_type": task_type,
            "model": model,
            "provider": provider,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "cost_usd": cost,
            "billed": provider != "stub",
            "latency_ms": latency_ms,
            "status": "fallback" if len(attempts) > 1 and provider != "stub" else "ok",
            "attempts": attempts,
            "errors": errors[:3],
            "channel": (context or {}).get("channel"),
            "workflow_id": (context or {}).get("workflow_id"),
            "agent": (context or {}).get("agent"),
        }
        self.history.append(record)
        if self._sink:
            try:
                self._sink(record)
            except Exception:  # noqa: BLE001 - telemetry must never break routing
                pass
        return {"model": model, "provider": provider, "text": resp["text"],
                "usage": usage, "cost_usd": cost, "record": record}

    # ----------------------------------------------------------- reporting
    def total_cost(self) -> float:
        return round(sum(r["cost_usd"] for r in self.history), 6)

    def total_tokens(self) -> int:
        return sum(r["total_tokens"] for r in self.history)

    def over_budget(self) -> bool:
        return self.total_cost() >= self.max_cost_usd

    def summary(self) -> dict:
        by_model: dict[str, dict] = {}
        by_provider: dict[str, dict] = {}
        by_task: dict[str, dict] = {}
        for record in self.history:
            for bucket, key in ((by_model, record["model"]),
                                (by_provider, record["provider"]),
                                (by_task, record["task_type"])):
                entry = bucket.setdefault(key, {"calls": 0, "tokens": 0, "cost_usd": 0.0,
                                                "latency_ms": 0})
                entry["calls"] += 1
                entry["tokens"] += record["total_tokens"]
                entry["cost_usd"] = round(entry["cost_usd"] + record["cost_usd"], 6)
                entry["latency_ms"] += record["latency_ms"]
        for bucket in (by_model, by_provider, by_task):
            for entry in bucket.values():
                entry["avg_latency_ms"] = round(entry["latency_ms"] / max(entry["calls"], 1))
        calls = len(self.history)
        return {
            "calls": calls,
            "tokens": self.total_tokens(),
            "cost_usd": self.total_cost(),
            "free_calls": sum(1 for r in self.history if not r["billed"]),
            "fallbacks": sum(1 for r in self.history if r["status"] == "fallback"),
            "avg_latency_ms": round(sum(r["latency_ms"] for r in self.history) / calls) if calls else 0,
            "by_model": by_model,
            "by_provider": by_provider,
            "by_task": by_task,
            "budget_usd": self.max_cost_usd,
        }


router = ModelRouter()
