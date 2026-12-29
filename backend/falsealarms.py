"""How often a home's alerts were recently closed as false alarms.

Information for the responder, nothing else: it never changes who is alerted,
in what order alerts are listed, or whether an alert is accepted.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from backend.database import Event

WINDOW = timedelta(days=30)


async def recent(db: AsyncSession, events) -> dict:
    """{event id: false alarms of the same home in the last 30 days, itself not counted}.
    Events without a household are left out."""
    homes = {e.household_id for e in events if e.household_id is not None}
    if not homes:
        return {}
    since = datetime.now(timezone.utc) - WINDOW
    rows = (await db.execute(
        select(Event.id, Event.household_id)
        .where(Event.household_id.in_(homes), Event.outcome == "false_alarm",
               Event.created_at >= since))).all()
    per_home: dict = {}
    for event_id, home in rows:
        per_home.setdefault(home, set()).add(event_id)
    return {e.id: len(per_home.get(e.household_id, set()) - {e.id})
            for e in events if e.household_id is not None}
