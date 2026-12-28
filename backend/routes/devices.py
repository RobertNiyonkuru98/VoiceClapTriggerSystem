"""Device heartbeat - lets the admin console show which wall devices are online.

POST /api/devices/heartbeat  {"device_id": "<device_token>"}
Devices call it about once a minute; a dispatch also counts as "seen".

GET /api/devices/me   header  X-Device-Token: <device_token>
Read-only identity check for the device UI ("which household am I linked to?").
It never updates last_seen and never returns the token or any contact details.

GET  /api/devices/alerts/{event_id}              what happened to my alert? (polled by the device)
POST /api/devices/alerts/{event_id}/false-alarm  the resident says it was a mistake
Both take X-Device-Token and only see the caller's own household (otherwise 404).
Neither updates last_seen.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import update

from backend.database import get_db, Household, Event, User
from backend.escalation import is_escalated
from backend.ratelimit import limit
from backend.settings import get_settings
from backend.syslog import write_log
from backend.routes.ws import manager, CATEGORY_ROLES

router = APIRouter()


def online_window_seconds() -> int:
    """A device counts as online if seen within this many seconds (default 3 heartbeats)."""
    return get_settings().device_online_seconds


def device_status(last_seen: datetime | None, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    if last_seen is None:
        return {"last_seen": None, "seconds_since_seen": None, "status": "never"}
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    age = max(0, int((now - last_seen).total_seconds()))
    return {
        "last_seen": last_seen.isoformat(),
        "seconds_since_seen": age,
        "status": "online" if age <= online_window_seconds() else "offline",
    }


class Heartbeat(BaseModel):
    device_id: str


@router.post("/devices/heartbeat", summary="Device keep-alive",
             dependencies=[Depends(limit("heartbeat", "MTEAS_RL_HEARTBEAT", 60))])
async def heartbeat(body: Heartbeat, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Household).where(Household.device_token == body.device_id))
    household = result.scalars().first()
    if not household:
        raise HTTPException(status_code=401, detail="Unknown device token")
    household.last_seen = datetime.now(timezone.utc)
    await db.commit()
    return {"status": "ok", "server_time": household.last_seen.isoformat()}


@router.get("/devices/me", summary="Who is this device? (read-only)",
            dependencies=[Depends(limit("device_me", "MTEAS_RL_DEVICE_ME", 60))])
async def device_me(x_device_token: str | None = Header(default=None),
                    db: AsyncSession = Depends(get_db)):
    """Token comes in a header (not the query string, which gets logged). Does NOT touch last_seen."""
    household = None
    if x_device_token:
        result = await db.execute(select(Household).where(Household.device_token == x_device_token))
        household = result.scalars().first()
    if not household:
        raise HTTPException(status_code=401, detail="Unknown device token")
    info = device_status(household.last_seen)
    # A household has no separate display name: owner_name is what the admin console shows.
    return {"household_name": household.owner_name, "owner_name": household.owner_name,
            "status": info["status"], "last_seen": info["last_seen"]}


# ── A device's own alerts ──────────────────────────────────────────────────

_DEVICE_STATUS = {"activated": "sent", "acknowledged": "accepted", "resolved": "resolved",
                  "cancelled": "cancelled", "false_alarm": "false_alarm"}
# Unit labels only: the device never learns a responder's name.
_ROLE_UNITS = {"police_responder": "Police", "fire_responder": "Fire",
               "health_responder": "Health", "admin": "Control room"}
_CATEGORY_UNITS = {"police": "Police", "danger": "Police", "fire": "Fire", "health": "Health"}
_MAX_ID = 2**31 - 1


async def _device_household(x_device_token: str | None = Header(default=None),
                            db: AsyncSession = Depends(get_db)) -> Household:
    household = None
    if x_device_token:
        result = await db.execute(select(Household).where(Household.device_token == x_device_token))
        household = result.scalars().first()
    if not household:
        raise HTTPException(status_code=401, detail="Unknown device token")
    return household


async def _own_event(event_id: int, household: Household, db: AsyncSession) -> Event:
    """The household's event, or 404 (same answer for 'not yours' and 'does not exist')."""
    event = None
    if 0 < event_id <= _MAX_ID:
        event = (await db.execute(select(Event).where(
            Event.id == event_id, Event.household_id == household.id))).scalars().first()
    if not event:
        raise HTTPException(status_code=404, detail="Alert not found")
    return event


@router.get("/devices/alerts/{event_id}", summary="Status of this device's alert (read-only)",
            dependencies=[Depends(limit("device_alert", "MTEAS_RL_DEVICE_ALERT", 120))])
async def device_alert(event_id: int, household: Household = Depends(_device_household),
                       db: AsyncSession = Depends(get_db)):
    event = await _own_event(event_id, household, db)
    unit = None
    if event.responded_at:
        role = (await db.execute(select(User.role).where(
            User.username == event.responder_name))).scalar()
        unit = _ROLE_UNITS.get(role) or _CATEGORY_UNITS.get(event.category or "")
    return {"id": event.id, "status": _DEVICE_STATUS.get(event.outcome, "sent"),
            "category": event.category, "responder_unit": unit,
            "accepted_at": event.responded_at,
            "escalated": is_escalated(event.outcome, event.created_at)}


@router.post("/devices/alerts/{event_id}/false-alarm", summary="Resident reports a false alarm",
             dependencies=[Depends(limit("false_alarm", "MTEAS_RL_FALSE_ALARM", 30))])
async def device_false_alarm(event_id: int, household: Household = Depends(_device_household),
                             db: AsyncSession = Depends(get_db)):
    event = await _own_event(event_id, household, db)
    # Atomic compare-and-set: a resolve (or a second false alarm) that got there first wins.
    updated = (await db.execute(
        update(Event)
        .where(Event.id == event.id, Event.outcome.in_(("activated", "acknowledged")))
        .values(outcome="false_alarm")
        .returning(Event.responder_name, Event.responded_at, Event.category)
    )).first()
    if updated is None:
        await db.rollback()
        raise HTTPException(status_code=409, detail="This alert can no longer be marked a false alarm")
    await db.commit()
    write_log("INFO", "devices", f"Event #{event_id} marked false alarm by the resident")
    responder_name, responded_at, category = updated
    await manager.broadcast(
        {"type": "status_update", "id": event_id, "outcome": "false_alarm",
         "responder_name": responder_name, "responded_at": responded_at, "source": "resident"},
        roles=CATEGORY_ROLES.get(category or "") or None,
    )
    return {"id": event_id, "status": "false_alarm"}
