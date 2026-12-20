import asyncio
import threading

import pytest

from packages.event_system.events import EventBus, bus, event


def test_publish_from_thread_reaches_async_subscriber():
    local = EventBus()

    async def main():
        received = []

        async def consume():
            async for e in local.stream("c1", heartbeat=0.1, max_seconds=3):
                received.append(e["type"])

        task = asyncio.create_task(consume())
        await asyncio.sleep(0.05)

        def worker():
            local.publish(event("c1", "step", n=1))
            local.publish(event("c1", "run.completed"))

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()
        await asyncio.wait_for(task, 5)
        return received

    assert asyncio.run(main()) == ["step", "run.completed"]


def test_late_subscriber_replays_history_and_terminates():
    local = EventBus()
    local.publish(event("c2", "a"))
    local.publish(event("c2", "b"))
    local.publish(event("c2", "run.completed"))

    async def collect():
        return [e["type"] async for e in local.stream("c2", max_seconds=2)]

    assert asyncio.run(collect()) == ["a", "b", "run.completed"]
    assert local.is_closed("c2")


def test_ordering_and_sequence_ids():
    local = EventBus()
    for i in range(5):
        local.publish(event("c3", "step", i=i))
    ids = [e["id"] for e in local.history("c3")]
    assert ids == sorted(ids) and len(set(ids)) == 5


def test_history_is_bounded():
    local = EventBus(max_history=10)
    for i in range(50):
        local.publish(event("c4", "step", i=i))
    history = local.history("c4")
    assert len(history) == 10 and history[-1]["i"] == 49


def test_channels_are_isolated_and_evicted():
    local = EventBus(max_channels=2)
    local.publish(event("a", "x"))
    local.publish(event("b", "x"))
    local.publish(event("c", "x"))
    assert local.history("a") == []
    assert local.history("b") and local.history("c")


def test_heartbeat_keeps_stream_alive():
    local = EventBus()

    async def main():
        events = []
        async for e in local.stream("idle", heartbeat=0.05, max_seconds=0.3):
            events.append(e["type"])
        return events

    assert "heartbeat" in asyncio.run(main())


def test_reset_clears_state():
    bus.reset()
    bus.publish(event("z", "x"))
    bus.reset()
    assert bus.history("z") == []
