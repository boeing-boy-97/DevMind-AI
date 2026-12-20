"""Event bus for live agent activity (SSE).

Design constraints that matter in production:

* The pipeline runs in a worker thread (BackgroundTasks), while SSE consumers
  live on the event loop. Publishing is therefore *thread-safe* and hands events
  to each subscriber's loop with ``call_soon_threadsafe``.
* Clients frequently connect *after* a run started (or finished). Every channel
  keeps a bounded history so late subscribers replay the full timeline.
* Memory is bounded: history per channel and the number of retained channels are
  both capped, oldest channels evicted first.
* Streams terminate deterministically on a terminal event or when the run is
  closed, so browsers do not reconnect forever.
"""
from __future__ import annotations

import asyncio
import threading
import time
import uuid
from collections import OrderedDict, deque
from typing import Any, AsyncIterator

MAX_HISTORY = 1000
MAX_CHANNELS = 200
TERMINAL_TYPES = {
    "run.completed", "run.failed", "run.blocked",
    "workflow.completed", "workflow.failed", "channel.closed",
}


class EventBus:
    def __init__(self, max_history: int = MAX_HISTORY, max_channels: int = MAX_CHANNELS):
        self._lock = threading.Lock()
        self._history: "OrderedDict[str, deque]" = OrderedDict()
        self._subs: dict[str, list[tuple[asyncio.Queue, asyncio.AbstractEventLoop]]] = {}
        self._closed: set[str] = set()
        self._max_history = max_history
        self._max_channels = max_channels
        self._seq = 0

    # ------------------------------------------------------------------ utils
    def _channel(self, event: dict) -> str:
        return str(event.get("channel") or event.get("workflow_id") or event.get("run_id") or "global")

    def _ensure_channel(self, channel: str) -> deque:
        history = self._history.get(channel)
        if history is None:
            history = deque(maxlen=self._max_history)
            self._history[channel] = history
            while len(self._history) > self._max_channels:
                oldest, _ = self._history.popitem(last=False)
                self._subs.pop(oldest, None)
                self._closed.discard(oldest)
        else:
            self._history.move_to_end(channel)
        return history

    # ---------------------------------------------------------------- publish
    def publish(self, event: dict) -> dict:
        """Record an event and fan it out. Safe to call from any thread."""
        channel = self._channel(event)
        enriched = {
            "id": None,
            "channel": channel,
            "ts": time.time(),
            **event,
        }
        with self._lock:
            self._seq += 1
            enriched["id"] = self._seq
            if enriched.get("type") in TERMINAL_TYPES:
                self._closed.add(channel)
            history = self._ensure_channel(channel)
            history.append(enriched)
            subscribers = list(self._subs.get(channel, []))

        for queue, loop in subscribers:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, enriched)
            except RuntimeError:  # loop already closed (client disconnected)
                self._drop_subscriber(channel, queue)
        return enriched

    def publish_many(self, events: list[dict]) -> None:
        for event in events:
            self.publish(event)

    # ------------------------------------------------------------- subscribe
    def _drop_subscriber(self, channel: str, queue: asyncio.Queue) -> None:
        with self._lock:
            subs = self._subs.get(channel, [])
            self._subs[channel] = [(q, l) for (q, l) in subs if q is not queue]

    def history(self, channel: str) -> list[dict]:
        with self._lock:
            return list(self._history.get(channel, ()))

    def is_closed(self, channel: str) -> bool:
        with self._lock:
            return channel in self._closed

    def close(self, channel: str, reason: str = "closed") -> dict:
        return self.publish({"channel": channel, "type": "channel.closed", "detail": reason})

    async def stream(self, channel: str, heartbeat: float = 15.0,
                     max_seconds: float | None = None) -> AsyncIterator[dict]:
        """Yield historical events, then live ones, until terminal or timeout."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue(maxsize=2048)
        with self._lock:
            self._subs.setdefault(channel, []).append((queue, loop))
            replay = list(self._history.get(channel, ()))
            already_closed = channel in self._closed
        started = time.time()
        last_seen_id = 0
        try:
            for event in replay:
                last_seen_id = max(last_seen_id, event.get("id") or 0)
                yield event
            if already_closed:
                return
            while True:
                if max_seconds is not None and time.time() - started > max_seconds:
                    return
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=heartbeat)
                except asyncio.TimeoutError:
                    yield {"type": "heartbeat", "channel": channel, "ts": time.time()}
                    continue
                if event.get("id", 0) <= last_seen_id:
                    continue  # already replayed from history
                last_seen_id = event.get("id", last_seen_id)
                yield event
                if event.get("type") in TERMINAL_TYPES:
                    return
        finally:
            self._drop_subscriber(channel, queue)

    def reset(self) -> None:
        """Test helper — clears all state."""
        with self._lock:
            self._history.clear()
            self._subs.clear()
            self._closed.clear()
            self._seq = 0


bus = EventBus()


def new_channel(prefix: str = "run") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def event(channel: str, type_: str, **payload: Any) -> dict:
    return {"channel": channel, "type": type_, **payload}
