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
POST /api/devices/alerts/{event_id}/answers      what the resident answered ("is anyone hurt?")
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import or_, update

from backend.answers import also_category, answer_fields, roles_for
from backend.database import get_db, Household, Event, User
from backend.escalation import is_escalated
from backend.ratelimit import limit
from backend import notify
from backend.settings import get_settings
from backend.syslog import write_log
from backend.routes.ws import manager, CATEGORY_ROLES
from backend.routes import listen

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


_POWER = ("mains", "battery", "battery_low")


def device_info(household: Household) -> dict:
    """What responders are told about a home's device."""
    return {**device_status(household.last_seen), "power": household.power}


class Heartbeat(BaseModel):
    device_id: str
    # what the device says about its supply; absent/unknown = it can not tell
    power: str | None = None


@router.post("/devices/heartbeat", summary="Device keep-alive",
             dependencies=[Depends(limit("heartbeat", "MTEAS_RL_HEARTBEAT", 60))])
async def heartbeat(body: Heartbeat, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Household).where(Household.device_token == body.device_id))
    household = result.scalars().first()
    if not household:
        raise HTTPException(status_code=401, detail="Unknown device token")
    household.last_seen = datetime.now(timezone.utc)
    power = body.power if body.power in _POWER else None
    changed, household.power = household.power != power, power
    await db.commit()
    if changed and power:
        write_log("INFO" if power == "mains" else "WARN", "devices",
                  f"Household #{household.id} device power: {power}")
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
                       x_listen_allowed: str | None = Header(default=None),
                       db: AsyncSession = Depends(get_db)):
    event = await _own_event(event_id, household, db)
    name, accepted_at = event.responder_name, event.responded_at
    category = event.category
    status = _DEVICE_STATUS.get(event.outcome, "sent")
    if event.outcome == "activated" and event.also_responded_at:
        # the added service accepted first: a responder really is coming
        name, accepted_at, status = event.also_responder_name, event.also_responded_at, "accepted"
        category = also_category(event.category, event.answer_situation)
    unit = None
    if accepted_at:
        role = (await db.execute(select(User.role).where(User.username == name))).scalar()
        unit = _ROLE_UNITS.get(role) or _CATEGORY_UNITS.get(category or "")
    # live listening: the device says if the home allows it now; "listen" asks it to start
    wanted = listen.device_poll(event.id, household.id,
                                x_listen_allowed == "1" and status == "accepted")
    people = await notify.summary(db, event.id)
    return {"id": event.id, "status": status, **({"listen": True} if wanted else {}),
            **({"people": people} if people else {}),
            "category": event.category, "responder_unit": unit,
            "accepted_at": accepted_at,
            "answers": {"hurt": event.answer_hurt, "situation": event.answer_situation},
            "escalated": is_escalated(event.outcome, event.created_at)}


class Answer(BaseModel):
    question: Literal["hurt", "situation"]
    answer: Literal["yes", "no", "fire", "medical", "danger", "no_answer"]


_ANSWERS = {"hurt": ("yes", "no", "no_answer"),
            "situation": ("fire", "medical", "danger", "no_answer")}


@router.post("/devices/alerts/{event_id}/answers", summary="Resident answers a question",
             dependencies=[Depends(limit("answers", "MTEAS_RL_ANSWERS", 30))])
async def device_answer(event_id: int, body: Answer, background: BackgroundTasks,
                        household: Household = Depends(_device_household),
                        db: AsyncSession = Depends(get_db)):
    """Idempotent. The first real answer stays (only "no_answer" can be replaced), so
    a later answer can never take a service away again."""
    if body.answer not in _ANSWERS[body.question]:
        raise HTTPException(status_code=422, detail="That answer does not fit the question")
    event = await _own_event(event_id, household, db)
    if event.outcome not in ("activated", "acknowledged"):
        raise HTTPException(status_code=409, detail="This alert is closed")
    column = getattr(Event, f"answer_{body.question}")
    free = column.is_(None)
    if body.answer != "no_answer":
        free = or_(free, column == "no_answer")
    stored = (await db.execute(
        update(Event)
        .where(Event.id == event.id, Event.outcome.in_(("activated", "acknowledged")), free)
        .values({column: body.answer})
        .returning(Event.id)
    )).first()
    await db.commit()
    await db.refresh(event)
    if stored:
        write_log("INFO", "devices", f"Event #{event_id} answer {body.question}: {body.answer}")
        await _announce_answer(event, household, body.question)
        if body.answer == "medical":     # a health alert now: the sector's volunteers hear of it
            background.add_task(notify.alert_people, event.id)
    return {"id": event.id, "stored": bool(stored),
            "answers": {"hurt": event.answer_hurt, "situation": event.answer_situation}}


async def _announce_answer(event: Event, household: Household, question: str) -> None:
    added = also_category(event.category, event.answer_situation)
    if question == "situation" and added:
        # to the added service this is a new incident: send all of it, so its console alarms
        ts = datetime.fromisoformat(event.timestamp)
        await manager.broadcast(
            {"type": "emergency_alert", "id": event.id, "timestamp": event.timestamp,
             "created_at": event.created_at.isoformat(), "keyword": event.keyword,
             "clap_count": event.clap_count, "category": event.category or "general",
             "modifier_phrase": event.modifier_phrase, "outcome": event.outcome,
             "responder_name": event.responder_name, "responded_at": event.responded_at,
             "escalated": False, **answer_fields(event),
             "stale": datetime.now(timezone.utc) - ts
             > timedelta(seconds=get_settings().stale_alert_seconds),
             "device": device_info(household),
             "location": {"owner_name": household.owner_name, "address": household.address,
                          "lat": household.lat, "lng": household.lng, "phone": household.phone}},
            roles=CATEGORY_ROLES[added],
        )
    await manager.broadcast({"type": "answers", "id": event.id, **answer_fields(event)},
                            roles=roles_for(event))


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
        .returning(Event.responder_name, Event.responded_at, Event.category, Event.answer_situation)
    )).first()
    if updated is None:
        await db.rollback()
        raise HTTPException(status_code=409, detail="This alert can no longer be marked a false alarm")
    await db.commit()
    listen.end_event(event_id)
    write_log("INFO", "devices", f"Event #{event_id} marked false alarm by the resident")
    responder_name, responded_at = updated.responder_name, updated.responded_at
    await manager.broadcast(
        {"type": "status_update", "id": event_id, "outcome": "false_alarm",
         "responder_name": responder_name, "responded_at": responded_at, "source": "resident"},
        roles=roles_for(updated),
    )
    return {"id": event_id, "status": "false_alarm"}
