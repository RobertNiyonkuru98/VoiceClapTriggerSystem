"""Tiny in-memory sliding-window rate limiter (single-process).

Good enough for one Render instance; use Redis if the backend is ever scaled out.
Limits are per client IP and can be tuned with env vars (requests per 60 s):
    MTEAS_RL_LOGIN    default 10   (brute-force protection on /api/auth/login)
    MTEAS_RL_SIGNUP   default 10
    MTEAS_RL_DISPATCH default 30   (per client IP)
Set a value to 0 to disable that limit.
"""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict[tuple[str, str], deque] = defaultdict(deque)
WINDOW = 60.0


def _client_ip(request: Request) -> str:
    # Behind Render's proxy the real client is the right-most X-Forwarded-For entry
    # (the one the proxy itself saw); earlier entries are client-controlled.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def limit(bucket: str, env_var: str, default: int):
    """FastAPI dependency factory: `Depends(limit("login", "MTEAS_RL_LOGIN", 10))`."""
    async def _dep(request: Request) -> None:
        max_hits = int(os.getenv(env_var, default))
        if max_hits <= 0:
            return
        now = time.monotonic()
        q = _hits[(bucket, _client_ip(request))]
        while q and now - q[0] > WINDOW:
            q.popleft()
        if len(q) >= max_hits:
            retry = max(1, int(WINDOW - (now - q[0])))
            raise HTTPException(status_code=429, detail="Too many requests",
                                headers={"Retry-After": str(retry)})
        q.append(now)
    return _dep


def reset() -> None:
    _hits.clear()
