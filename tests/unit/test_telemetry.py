import asyncio
import time

import pytest

from packages.model_router.router import ModelRouter, StubAdapter


class Boom:
    provider = "openai"

    async def complete(self, model, prompt, timeout=60):
        raise RuntimeError("quota exceeded")


class Fake:
    provider = "gemini"

    async def complete(self, model, prompt, timeout=60):
        await asyncio.sleep(0.01)
        return {"text": "hello", "usage": {"prompt_tokens": 100, "completion_tokens": 50}}


def test_stub_is_free_and_recorded():
    router = ModelRouter()
    result = asyncio.run(router.complete("coding", "hello world"))
    record = result["record"]
    assert record["provider"] == "stub"
    assert record["cost_usd"] == 0.0 and record["billed"] is False
    assert record["total_tokens"] > 0
    assert record["latency_ms"] >= 0
    assert router.total_cost() == 0.0


def test_fallback_chain_is_recorded():
    router = ModelRouter()
    router.openai = Boom()
    router.gemini = Fake()
    result = asyncio.run(router.complete("security", "audit"))
    record = result["record"]
    assert record["provider"] == "gemini"
    assert record["status"] == "fallback"
    assert "openai" in record["attempts"]
    assert record["cost_usd"] > 0  # real providers are billed
    assert record["errors"] and "quota" in record["errors"][0]


def test_sink_receives_records_and_cannot_break_routing():
    router = ModelRouter()
    seen = []
    router.set_sink(seen.append)
    asyncio.run(router.complete("coding", "one"))
    assert len(seen) == 1 and seen[0]["task_type"] == "coding"

    def exploding_sink(record):
        raise RuntimeError("db down")

    router.set_sink(exploding_sink)
    result = asyncio.run(router.complete("coding", "two"))
    assert result["text"]  # routing survived the broken sink


def test_summary_aggregates():
    router = ModelRouter()
    for task in ("coding", "coding", "security"):
        asyncio.run(router.complete(task, "x"))
    summary = router.summary()
    assert summary["calls"] == 3
    assert summary["by_task"]["coding"]["calls"] == 2
    assert summary["by_provider"]["stub"]["calls"] == 3
    assert summary["free_calls"] == 3


def test_context_is_propagated():
    router = ModelRouter()
    result = asyncio.run(router.complete("coding", "x", context={"channel": "c1", "agent": "coding"}))
    assert result["record"]["channel"] == "c1"
    assert result["record"]["agent"] == "coding"


def test_budget_helper():
    router = ModelRouter(max_cost_usd=0)
    asyncio.run(router.complete("coding", "x"))
    assert router.over_budget() is True
