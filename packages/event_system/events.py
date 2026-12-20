"""Event system: Redis pub/sub + SSE streaming."""
import json, asyncio
class EventBus:
    def __init__(self): self.subscribers = []
    async def publish(self, event: dict):
        for q in self.subscribers: q.put_nowait(event)
    def subscribe(self):
        q = asyncio.Queue(); self.subscribers.append(q); return q
bus = EventBus()
