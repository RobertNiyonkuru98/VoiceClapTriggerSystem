"""Live listening relay: one home device -> one accepting responder. One way.

    GET /api/events/{id}/listen   may I be offered "Listen"?          (JWT)
    WS  /ws/listen/responder      the responder pressed Listen        (JWT, browser origin)
    WS  /ws/listen/device         the home device sends its audio     (device token, no browser)

Audio is relayed from memory and never written anywhere. The device decides
whether there is any audio at all (it must be switched on at home); this side
checks who may receive it, again every second. Only "started" and "stopped" are
logged. Sessions live in this process (like the alert hub): one backend instance.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from typing import Optional

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from backend.auth import get_current_user, user_from_token
from backend.database import Event, Household, async_session, get_db
from backend.ratelimit import allow
from backend.settings import cors_origins
from backend.syslog import write_log

router = APIRouter()

RESPONDERS = ("police_responder", "fire_responder", "health_responder")   # never admin
MAX_SECONDS = 300            # per alert, all sessions together
AVAILABLE_TTL = 10.0         # the device says "allowed" on every status poll (3 s)
JOIN_TIMEOUT = 12.0          # for the device to connect after "Listen"
AUTH_TIMEOUT = 5.0
RESPONDER_SILENT = 6.0       # the console sends "alive" every 2 s
DEVICE_SILENT = 6.0
RECHECK = 1.0
QUEUE_FRAMES = 5             # half a second, then the oldest is dropped
MAX_FRAME = 6400             # bytes (200 ms of 16 kHz mono PCM16)
BYTES_PER_S = 32000
BURST = BYTES_PER_S          # one second above the normal rate, then frames are dropped

_available: dict = {}        # event_id -> when the device last said it allows listening
_sessions: dict = {}         # household_id -> Session
_used: dict = {}             # event_id -> seconds listened
_stopped_by_home: set = set()


class Session:
    def __init__(self, household_id: int, event_id: int, username: str):
        self.household_id = household_id
        self.event_id = event_id
        self.username = username
        self.created = time.monotonic()
        self.started: Optional[float] = None       # the device is connected
        self.logged = False                        # audio has really flowed
        self.reason: Optional[str] = None
        self.ended = asyncio.Event()
        self.audio: deque = deque(maxlen=QUEUE_FRAMES)
        self.notes: deque = deque()                # control messages to the responder
        self.wake = asyncio.Event()
        self.tokens = float(BURST)
        self.filled = time.monotonic()
        self.device_seen = self.responder_seen = time.monotonic()

    def end(self, reason: str) -> None:
        """Idempotent. Nothing still queued is delivered afterwards."""
        if self.reason is not None:
            return
        self.reason = reason
        self.audio.clear()
        if _sessions.get(self.household_id) is self:
            del _sessions[self.household_id]
        if self.started is not None:
            _used[self.event_id] = _used.get(self.event_id, 0.0) + time.monotonic() - self.started
        if self.logged:
            write_log("INFO", "listen", f"Event #{self.event_id}: live listening by "
                      f"{self.username} stopped ({reason})")
        self.ended.set()
        self.wake.set()

    def note(self, msg: dict) -> None:
        self.notes.append(msg)
        self.wake.set()

    def push(self, frame: bytes) -> None:
        now = time.monotonic()
        self.tokens = min(float(BURST), self.tokens + (now - self.filled) * BYTES_PER_S)
        self.filled = now
        if self.reason is not None or self.tokens < len(frame):
            return
        self.tokens -= len(frame)
        if not self.logged:
            self.logged = True
            write_log("INFO", "listen", f"Event #{self.event_id}: live listening by "
                      f"{self.username} started")
        self.audio.append(frame)                   # a full queue drops the oldest
        self.wake.set()


def end_event(event_id: int, reason: str = "closed") -> None:
    """The incident closed: stop at once."""
    for s in [s for s in _sessions.values() if s.event_id == event_id]:
        s.end(reason)


def device_poll(event_id: int, household_id: int, allowed: bool) -> bool:
    """From the device's status poll. True = a responder is waiting to listen."""
    if not allowed:
        _available.pop(event_id, None)
        return False
    _available[event_id] = time.monotonic()
    s = _sessions.get(household_id)
    return bool(s and s.event_id == event_id and s.started is None)


def is_available(event_id: int) -> bool:
    seen = _available.get(event_id)
    return (seen is not None and time.monotonic() - seen < AVAILABLE_TTL
            and event_id not in _stopped_by_home and _used.get(event_id, 0.0) < MAX_SECONDS)


async def accepted_household(db: AsyncSession, user: Optional[dict], event_id) -> Optional[int]:
    """The household id, only if `user` is a responder who ACCEPTED this open
    alert (the original service or an added one). Otherwise None."""
    if (not user or user["role"] not in RESPONDERS or not isinstance(event_id, int)
            or not 0 < event_id < 2**31):
        return None
    event = (await db.execute(select(Event).where(Event.id == event_id)
                              .execution_options(populate_existing=True))).scalars().first()
    if not event or event.household_id is None or event.outcome not in ("activated", "acknowledged"):
        return None
    name = user["username"]
    original = event.outcome == "acknowledged" and event.responder_name == name and event.responded_at
    added = event.also_responder_name == name and event.also_responded_at
    return event.household_id if original or added else None


@router.get("/api/events/{event_id}/listen", summary="Can I listen to this home?")
async def listen_available(event_id: int, user: dict = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)):
    mine = await accepted_household(db, user, event_id)
    return {"available": mine is not None and is_available(event_id)}


async def _first_message(ws: WebSocket) -> dict:
    try:
        msg = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=AUTH_TIMEOUT))
    except (asyncio.TimeoutError, ValueError, KeyError, WebSocketDisconnect, RuntimeError):
        return {}
    if not isinstance(msg, dict) or msg.get("type") != "auth" or not isinstance(msg.get("token"), str):
        return {}
    return msg


async def _close(ws: WebSocket, code: int = 1000, reason: Optional[str] = None) -> None:
    try:
        if reason:
            await ws.send_text(json.dumps({"type": "end", "reason": reason}))
        await ws.close(code=code)
    except Exception:
        pass                  # already gone


# ── Responder side ─────────────────────────────────────────────────────────

@router.websocket("/ws/listen/responder")
async def listen_responder(ws: WebSocket):
    if ws.headers.get("origin") not in cors_origins() or not allow(ws, "listen", "MTEAS_RL_LISTEN", 30):
        await ws.close(code=4403)
        return
    await ws.accept()
    msg = await _first_message(ws)
    event_id = msg.get("event_id")
    async with async_session() as db:
        user = await user_from_token(msg.get("token"), db)
        household = await accepted_household(db, user, event_id)
    if household is None:
        return await _close(ws, 4401 if user is None else 4403, "not_allowed")
    if not is_available(event_id):
        return await _close(ws, reason="not_available")
    old = _sessions.get(household)
    if old is not None:
        if old.username != user["username"]:
            return await _close(ws, reason="busy")
        old.end("replaced")
    s = _sessions[household] = Session(household, event_id, user["username"])
    s.note({"type": "waiting"})

    async def send() -> None:
        while s.reason is None:
            await s.wake.wait()
            s.wake.clear()
            while s.reason is None and (s.notes or s.audio):
                if s.notes:
                    await ws.send_text(json.dumps(s.notes.popleft()))
                else:
                    await ws.send_bytes(s.audio.popleft())

    async def receive() -> None:
        # anything from the responder only proves they are still there: nothing
        # is ever passed on to the home
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect" or message.get("bytes") is not None:
                return
            s.responder_seen = time.monotonic()

    async def watch() -> None:
        while s.reason is None:
            try:
                await asyncio.wait_for(s.ended.wait(), timeout=RECHECK)
                return
            except asyncio.TimeoutError:
                pass
            now = time.monotonic()
            async with async_session() as db:      # still accepted, open, active account?
                still = await accepted_household(db, await user_from_token(msg["token"], db), event_id)
            if still != household:
                s.end("closed")
            elif now - s.responder_seen > RESPONDER_SILENT:
                s.end("responder_left")
            elif s.started is None and now - s.created > JOIN_TIMEOUT:
                s.end("no_answer")
            elif s.started is not None and _used.get(event_id, 0.0) + now - s.started >= MAX_SECONDS:
                s.end("time_limit")

    tasks = [asyncio.create_task(t) for t in (send(), receive(), watch(), s.ended.wait())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if s.reason is None:
            failed = any(t.exception() for t in done)
            s.end("lost" if failed else "responder_left")
    finally:
        s.end("lost")                 # no-op unless this handler was cancelled
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await _close(ws, reason=s.reason)


# ── Home device side ───────────────────────────────────────────────────────

_HOME_REASONS = {"household": "household_stopped", "quiet": "quiet", "setting_off": "setting_off",
                 "time_limit": "time_limit", "screen_lost": "home_stopped",
                 "mic_lost": "home_stopped", "closed": "closed"}


@router.websocket("/ws/listen/device")
async def listen_device(ws: WebSocket):
    # browsers always send an Origin; the device never does
    if ws.headers.get("origin") is not None or not allow(ws, "listen_device", "MTEAS_RL_LISTEN", 30):
        await ws.close(code=4403)
        return
    await ws.accept()
    msg = await _first_message(ws)
    async with async_session() as db:
        household = (await db.execute(select(Household.id).where(
            Household.device_token == msg.get("token")))).scalar() if msg else None
    s = _sessions.get(household) if household is not None else None
    if s is None or s.event_id != msg.get("event_id") or s.started is not None:
        return await _close(ws, 4403, "not_wanted")
    s.started = s.device_seen = time.monotonic()
    left = int(MAX_SECONDS - _used.get(s.event_id, 0.0))
    s.note({"type": "started", "max_seconds": left})

    async def receive() -> None:
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                return
            s.device_seen = time.monotonic()
            frame, text = message.get("bytes"), message.get("text")
            if frame is not None:
                if len(frame) > MAX_FRAME or len(frame) % 2:
                    return s.end("bad_frame")
                s.push(frame)
                continue
            try:
                note = json.loads(text or "")
                kind, why = note.get("type"), note.get("reason")
            except (ValueError, AttributeError):
                return s.end("bad_frame")
            if kind == "stop":
                _available.pop(s.event_id, None)     # until the home says so again
                if why == "household":
                    _stopped_by_home.add(s.event_id)
                return s.end(_HOME_REASONS.get(why, "home_stopped"))

    async def keepalive() -> None:
        await ws.send_text(json.dumps({"type": "go"}))
        ticks = 0
        while s.reason is None and time.monotonic() - s.device_seen <= DEVICE_SILENT:
            try:
                await asyncio.wait_for(s.ended.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                ticks += 1
                if ticks % 2 == 0:
                    await ws.send_text(json.dumps({"type": "ok"}))

    tasks = [asyncio.create_task(t) for t in (receive(), keepalive())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        s.end("home_stopped")         # no-op if already ended for another reason
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await _close(ws, reason=s.reason)


def reset() -> None:
    for s in list(_sessions.values()):
        s.end("closed")
    for store in (_available, _sessions, _used, _stopped_by_home):
        store.clear()
