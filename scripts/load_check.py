#!/usr/bin/env python3
"""Load smoke test: sustained concurrency, latency percentiles and 5xx detection.

Example:
    python scripts/load_check.py --url http://localhost:8000 --duration 8 --concurrency 24

Reports p50/p95/p99 latency, requests/second, status histogram and the rate-limit
headers actually observed. Exits non-zero if any 5xx appears or p95 exceeds the
budget, so it can be wired into CI as a regression gate.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from collections import Counter

import httpx

DEFAULT_PATHS = ("/health", "/api/v1/agents", "/api/v1/usage/summary")


async def worker(client: httpx.AsyncClient, url: str, path: str, deadline: float,
                 results: list, stop: asyncio.Event) -> None:
    while time.time() < deadline and not stop.is_set():
        started = time.perf_counter()
        try:
            response = await client.get(f"{url}{path}")
            elapsed = (time.perf_counter() - started) * 1000
            results.append({"path": path, "status": response.status_code, "ms": elapsed,
                            "retry_after": response.headers.get("retry-after"),
                            "remaining": response.headers.get("x-ratelimit-remaining")})
        except httpx.HTTPError as exc:
            results.append({"path": path, "status": 0, "ms": 0.0, "error": str(exc)})


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round((pct / 100) * (len(ordered) - 1))))
    return round(ordered[index], 2)


async def run(args) -> dict:
    results: list[dict] = []
    deadline = time.time() + args.duration
    limits = httpx.Limits(max_connections=args.concurrency * 2,
                          max_keepalive_connections=args.concurrency)
    timeout = httpx.Timeout(args.timeout)
    async with httpx.AsyncClient(limits=limits, timeout=timeout) as client:
        paths = args.path or DEFAULT_PATHS
        stop = asyncio.Event()
        tasks = [asyncio.create_task(worker(client, args.url, paths[i % len(paths)],
                                            deadline, results, stop))
                 for i in range(args.concurrency)]
        started = time.perf_counter()
        await asyncio.gather(*tasks)
        wall = time.perf_counter() - started

    latencies = [r["ms"] for r in results if r["status"]]
    statuses = Counter(r["status"] for r in results)
    total = len(results)
    summary = {
        "target": args.url,
        "requests": total,
        "duration_s": round(wall, 2),
        "rps": round(total / wall, 1) if wall else 0,
        "status": {str(k): v for k, v in sorted(statuses.items())},
        "latency_ms": {
            "mean": round(statistics.fmean(latencies), 2) if latencies else 0.0,
            "p50": percentile(latencies, 50),
            "p95": percentile(latencies, 95),
            "p99": percentile(latencies, 99),
            "max": round(max(latencies), 2) if latencies else 0.0,
        },
        "rate_limited": statuses.get(429, 0),
        "errors": statuses.get(0, 0),
        "server_errors": sum(v for k, v in statuses.items() if 500 <= k < 600),
        "budget_ms": args.p95_budget,
    }
    summary["pass"] = (summary["server_errors"] == 0 and summary["errors"] == 0
                       and summary["latency_ms"]["p95"] <= args.p95_budget)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--duration", type=float, default=5.0)
    parser.add_argument("--concurrency", type=int, default=16)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--p95-budget", type=float, default=750.0, dest="p95_budget")
    parser.add_argument("--path", action="append",
                        help="path to hit (repeatable); defaults to health/agents/usage")
    args = parser.parse_args()
    summary = asyncio.run(run(args))
    print(json.dumps(summary, indent=2))
    return 0 if summary["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
