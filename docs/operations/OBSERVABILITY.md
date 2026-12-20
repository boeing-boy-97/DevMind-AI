# Observability & Knowledge

## What is recorded

Every LLM call produces one record:

| Field | Meaning |
|---|---|
| `provider`, `model` | who answered (`openai`, `gemini`, `stub`) |
| `task_type` | routing bucket (coding, security, code_review, …) |
| `prompt/completion/total_tokens` | usage as reported by the provider |
| `cost_usd`, `billed` | priced from the rate table; **stub calls are $0.00 and marked unbilled** |
| `latency_ms` | wall-clock time including fallbacks |
| `status` | `ok` or `fallback` |
| `attempts`, `errors` | the fallback chain that was tried |
| `channel`, `workflow_id`, `agent` | correlation to a run — filter telemetry per run |

Records are appended to a bounded in-memory ring **and** handed to a sink. The API's sink
persists to `model_calls` and publishes an `llm.call` event on the run's channel, so the UI
can show cost accruing live.

A broken sink can never break routing (exceptions are swallowed) — telemetry is best-effort,
never on the critical path.

## Cost honesty

The dev stub answers without a key and is billed at **zero**. Previously it was priced like
`gpt-4o`, which made demo runs look expensive; that was a lie in the other direction and is
now fixed. Real providers are priced from `PRICE_PER_1K`.

## Endpoints

- `GET /api/v1/usage/summary` — totals, plus breakdowns by provider / model / task, fallback
  and free-call counts, and the live in-process session summary.
- `GET /api/v1/usage/calls?limit=&channel=` — recent calls, filterable per run.

The Monitoring Center polls these every 5 seconds and renders totals, breakdown tables and the
recent-call feed.

## Knowledge Center

Reports are captured automatically (builds, engineering runs, workflows) as searchable entries:

- **ranking** = term coverage in `title`/`tags`/`summary`/`body` weighted × coverage ratio,
  with recency as the tie-break. No embeddings, no external service, deterministic.
- `body` is flattened from the structured report, so a search for `sqlite`, `rollback` or
  `pull-request` finds the run that mentions it.
- `source_id` makes ingestion idempotent — re-running a report updates rather than duplicates.
- Manual notes (`POST /knowledge`) let the team record decisions and incidents next to the
  machine-generated records.

Capture failures are logged and never fail a run.
