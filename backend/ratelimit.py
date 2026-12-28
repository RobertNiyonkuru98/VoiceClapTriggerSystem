"""Tiny in-memory sliding-window rate limiter (single-process).

Good enough for one Render instance; use Redis if the backend is ever scaled out.
Limits are per client IP and can be tuned with env vars (requests per 60 s):
    MTEAS_RL_LOGIN    default 10   (brute-force protection on /api/auth/login)
    MTEAS_RL_SIGNUP   default 10
    MTEAS_RL_DISPATCH default 30   (per client IP)
Set a value to 0 to disable that limit.

    MTEAS_TRUSTED_PROXY_HOPS  default 1  number of trusted reverse proxies in
        front of the app. The client IP is the Nth entry from the right of
        X-Forwarded-For (entries further left are client-controlled).
        0 = ignore the header and use the socket peer.
"""
from __future__ import annotations

from backend.settings import get_settings, rate_limit
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict[tuple[str, str], deque] = defaultdict(deque)
WINDOW = 60.0
_last_sweep = 0.0


def _client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    try:
        hops = get_settings().trusted_proxy_hops
    except ValueError:
        hops = 1
    fwd = request.headers.get("x-forwarded-for")
    if hops <= 0 or not fwd:
        return peer
    parts = [p.strip() for p in fwd.split(",") if p.strip()]
    if len(parts) < hops:
        return peer          # fewer entries than trusted proxies: header is not ours
    return parts[-hops]


def _sweep(now: float) -> None:
    """Drop buckets whose newest hit is outside the window (bounds memory)."""
    global _last_sweep
    if now - _last_sweep < WINDOW:
        return
    _last_sweep = now
    for key in [k for k, q in _hits.items() if not q or now - q[-1] > WINDOW]:
        del _hits[key]


def _hit(conn, bucket: str, env_var: str, default: int) -> int:
    """Count one request. 0 = allowed, else the seconds to wait."""
    max_hits = rate_limit(env_var, default)
    if max_hits <= 0:
        return 0
    now = time.monotonic()
    _sweep(now)
    q = _hits[(bucket, _client_ip(conn))]
    while q and now - q[0] > WINDOW:
        q.popleft()
    if len(q) >= max_hits:
        return max(1, int(WINDOW - (now - q[0])))
    q.append(now)
    return 0


def allow(conn, bucket: str, env_var: str, default: int) -> bool:
    """For WebSockets: may this client open another one?"""
    return _hit(conn, bucket, env_var, default) == 0


def limit(bucket: str, env_var: str, default: int):
    """FastAPI dependency factory: `Depends(limit("login", "MTEAS_RL_LOGIN", 10))`."""
    async def _dep(request: Request) -> None:
        retry = _hit(request, bucket, env_var, default)
        if retry:
            raise HTTPException(status_code=429, detail="Too many requests",
                                headers={"Retry-After": str(retry)})
    return _dep


def reset() -> None:
    global _last_sweep
    _hits.clear()
    _last_sweep = 0.0
