"""Token-bucket rate limiting and stream concurrency caps.

In-process by default (correct for a single API instance, and for tests); the same
interface is what a Redis-backed limiter would implement so a multi-instance
deployment can swap the store without touching call sites.

Every limit is a *budget per identity per rule*, so one noisy tenant cannot starve
another, and misconfigured clients get a clear `429` with `Retry-After` instead of
timing out.
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Callable, Iterable, Optional


@dataclass(frozen=True)
class Rule:
    """`limit` requests per `window_s` seconds."""
    limit: int
    window_s: float = 60.0
    burst: Optional[int] = None

    def __post_init__(self) -> None:
        if self.limit < 1:
            raise ValueError("limit must be >= 1")
        if self.window_s <= 0:
            raise ValueError("window_s must be > 0")

    @property
    def capacity(self) -> int:
        return max(1, self.burst or self.limit)

    @property
    def refill_per_s(self) -> float:
        return self.limit / self.window_s

    def scaled(self, factor: float) -> "Rule":
        return Rule(limit=max(1, int(self.limit * factor)), window_s=self.window_s,
                    burst=max(1, int(self.capacity * factor)))


DEFAULT_RULES: dict[str, Rule] = {
    "read": Rule(limit=1200, window_s=60, burst=240),     # list/detail endpoints
    "write": Rule(limit=240, window_s=60, burst=60),       # creates and edits
    "run": Rule(limit=120, window_s=60, burst=40),         # anything that spawns agents/tests
    "sse": Rule(limit=60, window_s=60, burst=12),          # stream connections opened
    "auth": Rule(limit=20, window_s=60, burst=10),         # unauthenticated/sensitive
}

PLAN_MULTIPLIERS = {"free": 1.0, "starter": 2.0, "pro": 5.0, "advanced": 10.0, "team": 20.0}


@dataclass(frozen=True)
class Decision:
    allowed: bool
    rule: str
    limit: int
    remaining: int
    reset_after: float
    retry_after: float = 0.0

    def headers(self) -> dict[str, str]:
        headers = {"X-RateLimit-Rule": self.rule, "X-RateLimit-Limit": str(self.limit),
                   "X-RateLimit-Remaining": str(max(0, self.remaining)),
                   "X-RateLimit-Reset": str(int(self.reset_after) + 1)}
        if not self.allowed:
            headers["Retry-After"] = str(max(1, int(self.retry_after + 0.999)))
        return headers


class _Bucket:
    __slots__ = ("tokens", "updated")

    def __init__(self, tokens: float, updated: float) -> None:
        self.tokens = tokens
        self.updated = updated

    def take(self, rule: Rule, cost: float, now: float) -> tuple[bool, float, float]:
        elapsed = max(0.0, now - self.updated)
        self.tokens = min(rule.capacity, self.tokens + elapsed * rule.refill_per_s)
        self.updated = now
        if self.tokens >= cost:
            self.tokens -= cost
            return True, 0.0, self.tokens
        deficit = cost - self.tokens
        wait = deficit / rule.refill_per_s
        return False, wait, self.tokens


class RateLimiter:
    def __init__(self, rules: Optional[dict[str, Rule]] = None, *,
                 clock: Callable[[], float] = time.monotonic, max_keys: int = 20_000) -> None:
        self.rules = dict(rules or DEFAULT_RULES)
        self.clock = clock
        self.max_keys = max_keys
        self._buckets: OrderedDict[tuple[str, str], _Bucket] = OrderedDict()
        self._lock = threading.Lock()
        self.blocked = 0

    @classmethod
    def from_env(cls, env: Optional[dict] = None) -> "RateLimiter":
        """Rules can be tuned per deployment: `DEVMIND_RATE_READ_PER_MIN=300` etc."""
        import os
        env = os.environ if env is None else env
        rules = dict(DEFAULT_RULES)
        for name, base in DEFAULT_RULES.items():
            raw = env.get(f"DEVMIND_RATE_{name.upper()}_PER_MIN", "").strip()
            if not raw:
                continue
            try:
                limit = max(1, int(raw))
            except ValueError:
                continue
            rules[name] = Rule(limit=limit, window_s=base.window_s,
                               burst=max(1, limit // 5))
        return cls(rules)

    # -- configuration -----------------------------------------------------
    def rule(self, name: str) -> Rule:
        return self.rules.get(name) or self.rules["read"]

    def rule_for_plan(self, name: str, plan: str) -> Rule:
        return self.rule(name).scaled(PLAN_MULTIPLIERS.get((plan or "free").lower(), 1.0))

    def set_rule(self, name: str, rule: Rule) -> None:
        with self._lock:
            self.rules[name] = rule
            for key in [k for k in self._buckets if k[1] == name]:
                del self._buckets[key]

    # -- accounting --------------------------------------------------------
    def check(self, identity: str, rule_name: str, *, cost: float = 1.0,
              plan: str = "free") -> Decision:
        rule = self.rule_for_plan(rule_name, plan)
        key = (identity, rule_name)
        with self._lock:
            bucket = self._buckets.get(key)
            now = self.clock()
            if bucket is None:
                bucket = _Bucket(float(rule.capacity), now)
                self._buckets[key] = bucket
                self._evict()
            else:
                self._buckets.move_to_end(key)
            ok, wait, tokens = bucket.take(rule, cost, now)
            if not ok:
                self.blocked += 1
        return Decision(allowed=ok, rule=rule_name, limit=rule.capacity,
                        remaining=int(tokens), reset_after=rule.window_s, retry_after=wait)

    def reset(self, identity: Optional[str] = None) -> None:
        with self._lock:
            if identity is None:
                self._buckets.clear()
                self.blocked = 0
            else:
                for key in [k for k in self._buckets if k[0] == identity]:
                    del self._buckets[key]

    def _evict(self) -> None:
        while len(self._buckets) > self.max_keys:
            self._buckets.popitem(last=False)

    def stats(self) -> dict:
        with self._lock:
            return {"keys": len(self._buckets), "blocked": self.blocked,
                    "rules": {name: r.limit for name, r in self.rules.items()}}


class ConcurrencyLimiter:
    """Cap simultaneous long-lived connections (SSE streams) per identity."""

    def __init__(self, max_per_key: int = 4) -> None:
        self.max_per_key = max_per_key
        self._active: dict[str, int] = {}
        self._lock = threading.Lock()

    def acquire(self, key: str) -> bool:
        with self._lock:
            current = self._active.get(key, 0)
            if current >= self.max_per_key:
                return False
            self._active[key] = current + 1
            return True

    def release(self, key: str) -> None:
        with self._lock:
            current = self._active.get(key, 0)
            if current <= 1:
                self._active.pop(key, None)
            else:
                self._active[key] = current - 1

    def active(self, key: str) -> int:
        with self._lock:
            return self._active.get(key, 0)

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._active)


def classify(method: str, path: str, *, heavy_paths: Iterable[str] = ()) -> str:
    """Pick a rule bucket for a request."""
    if method in ("GET", "HEAD", "OPTIONS"):
        return "read"
    lowered = path.lower()
    if any(fragment in lowered for fragment in heavy_paths):
        return "run"
    return "write"
