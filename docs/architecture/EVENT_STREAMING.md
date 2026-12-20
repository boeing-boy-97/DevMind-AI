# Live Event Streaming

Agents are slow and users distrust spinners. Every run publishes a structured
event timeline that is streamed to the browser over Server-Sent Events.

## Bus (`packages/event_system/events.py`)

| Property | Implementation |
|---|---|
| Thread safety | pipeline runs in a worker thread; events are handed to each subscriber loop via `loop.call_soon_threadsafe` |
| Late joiners | bounded per-channel history (default 1000) is replayed on subscribe |
| Memory | channels capped (default 200), oldest evicted with their history |
| Termination | terminal types (`run.completed`, `run.blocked`, `run.failed`, `workflow.*`, `channel.closed`) close the stream |
| Idle | heartbeat frames every 15 s keep proxies from timing out |
| Isolation | channels are per run / workflow — one noisy run never reaches another |

## Event shape

```json
{"id": 42, "channel": "run_ab12", "ts": 1734700000.12, "type": "step",
 "name": "baseline_tests", "status": "ok", "detail": "297 passed / 0 failed"}
```

Common types: `run.started`, `step`, `agent.message`, `patch.applied`,
`patch.diff`, `patch.reverted`, `tests.result`, `review.completed`,
`pull_request.opened`, `run.completed`, `run.blocked`, `run.failed`,
`workflow.started`, `agent.started`, `workflow.completed`, `heartbeat`.

## Endpoints

- `GET /api/v1/engineering/runs/{id}/events`
- `GET /api/v1/workflows/{id}/events`

Both replay history first, then stream live, and end with an `event: done` frame.

## Frontend plumbing

`streamEvents(channel, onEvent)` in `apps/web/lib/api.ts` wraps `EventSource`.
The Next.js catch-all proxy detects `text/event-stream` and pipes the body
through untouched — buffering the response would defeat the entire feature
(verified by watching event timestamps arrive progressively).

## Why SSE rather than WebSockets

The traffic is one-directional (server → browser), it reconnects automatically,
and it survives plain HTTP proxies and serverless front ends. Commands continue
to use REST, which keeps authorisation and auditing on a single path.
