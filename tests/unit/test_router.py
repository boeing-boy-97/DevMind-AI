import asyncio
from packages.model_router.router import router
def test_router_stub():
    r = asyncio.run(router.complete("coding", "hello"))
    assert "text" in r and r["provider"] in ("stub","openai","gemini")
