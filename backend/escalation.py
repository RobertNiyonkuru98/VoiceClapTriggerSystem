"""Escalation of alerts nobody has acknowledged.

"Escalated" is derived at read time: still 'activated' MTEAS_ESCALATE_SECONDS after
the backend received it. A small background task also announces each escalation once
over the responder WebSocket. It only informs; nothing is ever dispatched.

The "already announced" set is in memory, so after a restart a still-unacknowledged
alert is announced again. That is harmless (clients just set the same flag, and REST
carries `escalated` for anyone who missed the message).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy.future import select

from backend import database
from backend.answers import roles_for
from backend.routes.ws import manager
from backend.settings import get_settings
from backend.syslog import write_log

TICK_SECONDS = 5.0
_announced: set[int] = set()


def is_escalated(outcome: str, created_at: datetime | None, now: datetime | None = None) -> bool:
    # created_at is the server's receipt time: a device clock cannot skew it.
    if outcome != "activated" or created_at is None:
        return False
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return (now - created_at).total_seconds() >= get_settings().escalate_seconds


async def escalate_once() -> list[int]:
    """Announce alerts that have newly escalated; returns their ids."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=get_settings().escalate_seconds)
    async with database.async_session() as db:
        rows = (await db.execute(
            select(database.Event.id, database.Event.category, database.Event.answer_situation)
            .where(database.Event.outcome == "activated", database.Event.created_at <= cutoff)
            .order_by(database.Event.id)
        )).all()
    _announced.intersection_update(row.id for row in rows)   # forget handled alerts
    new = [row for row in rows if row.id not in _announced]
    for row in new:
        event_id = row.id
        _announced.add(event_id)
        await manager.broadcast({"type": "escalation", "id": event_id,
                                 "category": row.category or "general", "escalated": True},
                                roles=roles_for(row))
        write_log("WARN", "escalation", f"Event #{event_id} not acknowledged in time - escalated")
    return [row.id for row in new]


async def _run() -> None:
    while True:
        await asyncio.sleep(TICK_SECONDS)
        try:
            await escalate_once()
        except Exception as exc:   # a database hiccup must not end escalation for good
            print(f"[Escalation] check failed: {type(exc).__name__}: {exc}")


def start() -> asyncio.Task:
    _announced.clear()
    return asyncio.create_task(_run())


async def stop(task: asyncio.Task) -> None:
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
