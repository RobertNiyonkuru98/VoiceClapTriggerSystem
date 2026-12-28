"""WebSocket hub — real-time alert broadcast to responder browsers.

Clients connect to /ws/responder and must send {"type":"auth","token":"<jwt>"}
as their first message (within AUTH_TIMEOUT seconds). The role is derived
server-side from the user's DB record; otherwise the socket is closed with 4401.
When a dispatch event arrives (via POST /api/dispatch), the dispatch route
calls `manager.broadcast()` which pushes JSON to every connected client
whose role matches the emergency category.
"""
from __future__ import annotations

import asyncio
import json
from typing import Dict, Optional, Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.auth import user_from_token
from backend.database import async_session

router = APIRouter()

AUTH_TIMEOUT = 5.0
WS_UNAUTHORIZED = 4401
_RESPONDER_ROLES = {"health_responder", "fire_responder", "police_responder"}


# Category → which responder roles to notify (admins receive everything).
CATEGORY_ROLES: dict[str, list[str]] = {
    "fire":    ["fire_responder"],
    "health":  ["health_responder"],
    "danger":  ["police_responder"],
    "police":  ["police_responder"],
}


class _ConnectionManager:
    def __init__(self):
        # role -> set of live WebSocket connections
        self._connections: Dict[str, Set[WebSocket]] = {}

    async def connect(self, ws: WebSocket, role: str) -> None:
        # ws is already accepted (the auth handshake happens after accept)
        self._connections.setdefault(role, set()).add(ws)
        print(f"[WS] +1 connection  role={role!r}  "
              f"total={sum(len(v) for v in self._connections.values())}")

    def disconnect(self, ws: WebSocket, role: str) -> None:
        self._connections.get(role, set()).discard(ws)
        print(f"[WS] -1 connection  role={role!r}  "
              f"total={sum(len(v) for v in self._connections.values())}")

    async def broadcast(self, message: dict, roles: list[str] | None = None) -> None:
        """Send `message` to all connections, or only to `roles` if given."""
        text = json.dumps(message, default=str)
        if roles is None:
            targets = {ws for conns in self._connections.values() for ws in conns}
        else:
            targets = {ws for r in roles for ws in self._connections.get(r, set())}
            # always include 'all' subscribers (admins)
            targets |= self._connections.get("all", set())

        dead: list[WebSocket] = []
        for ws in list(targets):
            try:
                await ws.send_text(text)
            except Exception:
                dead.append(ws)

        for ws in dead:
            for conns in self._connections.values():
                conns.discard(ws)


# Singleton shared by dispatch route + WebSocket endpoint
manager = _ConnectionManager()


async def _authenticate(ws: WebSocket) -> Optional[str]:
    """Run the first-message handshake; return the subscription key or None."""
    try:
        raw = await asyncio.wait_for(ws.receive_text(), timeout=AUTH_TIMEOUT)
        msg = json.loads(raw)
    except (asyncio.TimeoutError, ValueError, WebSocketDisconnect, RuntimeError):
        return None
    if not isinstance(msg, dict) or msg.get("type") != "auth" or not isinstance(msg.get("token"), str):
        return None
    async with async_session() as db:
        user = await user_from_token(msg["token"], db)
    if user is None:
        return None
    if user["role"] == "admin":
        return "all"                      # admins see every alert
    if user["role"] in _RESPONDER_ROLES:
        return user["role"]
    return None


@router.websocket("/ws/responder")
async def responder_websocket(ws: WebSocket):
    """
    Authenticated alert feed. First client message must be
    {"type": "auth", "token": "<jwt>"}; the role is derived server-side.
    The server replies {"type": "auth_ok"} and then pushes 'emergency_alert' /
    'status_update' JSON messages. Bad/missing auth closes with code 4401.
    """
    await ws.accept()
    role = await _authenticate(ws)
    if role is None:
        await ws.close(code=WS_UNAUTHORIZED)
        return
    await ws.send_text(json.dumps({"type": "auth_ok", "role": role}))
    await manager.connect(ws, role)
    try:
        while True:
            await ws.receive_text()   # keep alive; client sends periodic pings
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(ws, role)
