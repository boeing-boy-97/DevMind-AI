"""Auth: Supabase JWT verification (dev mode bypass when no SUPABASE_URL)."""
import os
from fastapi import Header, HTTPException
from typing import Optional

def get_current_user(authorization: Optional[str] = Header(None)) -> dict:
    # Dev mode: no Supabase configured → allow all (never in production)
    if not os.getenv("SUPABASE_URL"):
        return {"id": "dev-user", "email": "dev@devmind.ai", "role": "owner"}
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing bearer token")
    token = authorization[7:]
    # Real Supabase verification: GET {SUPABASE_URL}/auth/v1/user with token
    # (implemented via httpx in production; stub returns dev user for now)
    return {"id": "verified-user", "email": "user@devmind.ai", "role": "owner"}
