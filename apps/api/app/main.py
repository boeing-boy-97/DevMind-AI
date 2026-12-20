import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router, stream_limiter
from app.db import ModelCall, SessionLocal, ensure_columns
from app.middleware import BodyLimitMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware
from packages.event_system.events import bus
from packages.model_router.router import router as model_router
from packages.security.ratelimit import RateLimiter


def record_model_call(record: dict) -> None:
    """Telemetry sink: persist each LLM call and announce it on the bus."""
    db = SessionLocal()
    try:
        db.add(ModelCall(
            id=record["id"], task_type=record.get("task_type", ""),
            model=record.get("model", ""), provider=record.get("provider", ""),
            prompt_tokens=record.get("prompt_tokens", 0),
            completion_tokens=record.get("completion_tokens", 0),
            total_tokens=record.get("total_tokens", 0),
            cost_usd=float(record.get("cost_usd", 0.0)),
            latency_ms=record.get("latency_ms", 0),
            status=record.get("status", "ok"),
            channel=record.get("channel") or "",
            workflow_id=record.get("workflow_id") or "",
            agent=record.get("agent") or "",
            detail={k: record.get(k) for k in ("billed", "attempts", "errors")},
        ))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()
    channel = record.get("channel")
    if channel:
        bus.publish({"channel": channel, "type": "llm.call", "model": record.get("model"),
                     "provider": record.get("provider"), "cost_usd": record.get("cost_usd"),
                     "tokens": record.get("total_tokens"),
                     "latency_ms": record.get("latency_ms")})


model_router.set_sink(record_model_call)
ensure_columns()

app = FastAPI(title="DevMind AI API", version="1.0.0")

# Rate limiting is per identity, in-process by default. Tests and multi-instance
# deployments can swap `app.state.rate_limiter` for a shared store.
app.state.rate_limiter = RateLimiter.from_env()
app.state.stream_limiter = stream_limiter

app.add_middleware(RateLimitMiddleware, limiter_provider=lambda: app.state.rate_limiter)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(BodyLimitMiddleware)
# CORS is added last so it wraps everything — a 429 or 413 still carries CORS headers.
_origins = [o.strip() for o in os.environ.get(
    "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_origin_regex=r"https://[a-z0-9-]+\.e2b\.app",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Retry-After", "X-RateLimit-Limit", "X-RateLimit-Remaining",
                    "X-RateLimit-Rule", "X-RateLimit-Reset"],
)

app.include_router(router, prefix="/api/v1")


@app.get("/health")
def health():
    return {"status": "ok", "service": "devmind-api", "version": "1.0.0"}
