"""POST /api/dispatch — receives an emergency event from the PyQt device app.

The device POSTs here every time an alert fires or is cancelled.
The event is persisted to SQLite and broadcast to all connected responder
WebSocket clients whose role matches the emergency category.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from backend.database import get_db, Event, Household
from backend.routes.ws import manager, CATEGORY_ROLES as _CATEGORY_ROLES
from backend.routes.admin import write_log
from backend.routes.devices import device_info
from backend.ratelimit import limit
from backend import falsealarms, notify
from backend.settings import get_settings
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

router = APIRouter()

# Dev only: accept events from devices with no registered household token.
# The event is stored without a household (no location on the map).
ALLOW_UNREGISTERED = get_settings().allow_unregistered_devices

class DispatchPayload(BaseModel):
    keyword:       str
    clap_count:    int = 0
    category:      Optional[str] = None
    modifier_phrase: Optional[str] = None
    outcome:       str = "activated"     # "activated" | "cancelled"
    dispatch_text: Optional[str] = None
    device_id:     str = "local"
    timestamp:     Optional[str] = None
    client_event_id: Optional[str] = Field(default=None, max_length=64)


MAX_FUTURE_SKEW = timedelta(hours=24)
# An alert older than this when it reaches us (offline spool replay) is still shown,
# but flagged so responders don't mistake it for something happening right now.
STALE_ALERT_SECONDS = get_settings().stale_alert_seconds


def normalize_timestamp(raw: Optional[str]) -> str:
    """Device-supplied timestamp -> aware UTC ISO string.

    Naive values are treated as UTC; unparsable or >24 h in the future values
    fall back to server time so a device can't spoof ordering or break stats.
    """
    now = datetime.now(timezone.utc)
    if not raw:
        return now.isoformat()
    try:
        t = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return now.isoformat()
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    t = t.astimezone(timezone.utc)
    if t - now > MAX_FUTURE_SKEW:
        return now.isoformat()
    return t.isoformat()


@router.post("/dispatch", summary="Receive dispatch event from device",
             dependencies=[Depends(limit("dispatch", "MTEAS_RL_DISPATCH", 30))])
async def receive_dispatch(payload: DispatchPayload, background: BackgroundTasks,
                           db: AsyncSession = Depends(get_db)):
    ts = normalize_timestamp(payload.timestamp)

    # Look up household by device_token
    result = await db.execute(select(Household).where(Household.device_token == payload.device_id))
    household = result.scalars().first()
    
    # Unknown device tokens are rejected unless dev mode explicitly allows
    # unregistered devices (e.g. the GUI's inject/test path sends "local").
    if not household and not ALLOW_UNREGISTERED:
        write_log("WARN", "dispatch", "Rejected dispatch from an unregistered device")
        raise HTTPException(status_code=401, detail="Unknown device token")

    if household:
        household.last_seen = datetime.now(timezone.utc)   # an alert also proves the device is alive

    if payload.client_event_id:
        dup = (await db.execute(select(Event).where(
            Event.device_id == payload.device_id,
            Event.client_event_id == payload.client_event_id))).scalars().first()
        if dup:
            await db.commit()   # keep the last_seen update
            return {"id": dup.id, "status": "duplicate", "timestamp": dup.timestamp}

    event = Event(
        client_event_id=payload.client_event_id,
        timestamp=ts,
        keyword=payload.keyword,
        clap_count=payload.clap_count,
        category=payload.category,
        modifier_phrase=payload.modifier_phrase,
        outcome=payload.outcome,
        device_id=payload.device_id,
        dispatch_text=payload.dispatch_text,
        household_id=household.id if household else None
    )
    db.add(event)
    try:
        await db.commit()
    except IntegrityError:   # two copies of the same alert raced past the check above
        await db.rollback()
        dup = (await db.execute(select(Event).where(
            Event.device_id == payload.device_id,
            Event.client_event_id == payload.client_event_id))).scalars().first()
        if dup:
            return {"id": dup.id, "status": "duplicate", "timestamp": dup.timestamp}
        raise
    await db.refresh(event)
    event_id = event.id
    write_log("INFO", "dispatch", f"Event #{event_id} received from household {household.id if household else 'unregistered'} — outcome: {payload.outcome}, category: {payload.category or 'general'}")

    # Broadcast only for activated alerts (no need to alarm on cancellations)
    if payload.outcome == "activated":
        target_roles = _CATEGORY_ROLES.get(payload.category or "", [])
        
        # Build broadcast payload, including household location if found
        broadcast_data = {
            "type":         "emergency_alert",
            "id":           event_id,
            "timestamp":    ts,
            "created_at":   ts,   # same field the REST /api/events uses; the CAD UI reads it
            "keyword":      payload.keyword,
            "clap_count":   payload.clap_count,
            "category":     payload.category or "general",
            "modifier_phrase": payload.modifier_phrase,
            "outcome":      payload.outcome,
            "escalated":    False,
            "dispatch_text": payload.dispatch_text,
            "stale": (datetime.now(timezone.utc) - datetime.fromisoformat(ts)).total_seconds() > STALE_ALERT_SECONDS,
            "location": None,
            "device": None,
            "false_alarms_30d": (await falsealarms.recent(db, [event])).get(event_id, 0),
        }
        
        if household:
            broadcast_data["device"] = device_info(household)
            broadcast_data["location"] = {
                "owner_name": household.owner_name,
                "address": household.address,
                "lat": household.lat,
                "lng": household.lng,
                "phone": household.phone
            }

        await manager.broadcast(
            broadcast_data,
            roles=target_roles or None,   # None = broadcast to all
        )

    if payload.outcome == "activated" and household:
        # runs as soon as the answer is on its way: the people around the home are told
        # at the same time as the responders, and can not slow the device down
        background.add_task(notify.alert_people, event_id)

    return {"id": event_id, "status": "received", "timestamp": ts}
