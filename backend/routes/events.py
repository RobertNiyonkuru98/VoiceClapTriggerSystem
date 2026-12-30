"""Event log routes — for the Admin and Responder dashboards.

GET   /api/events                    list events (filterable; a responder gets only their alerts)
GET   /api/events/stats              aggregate counts (same limit)
PATCH /api/events/{id}/status        acknowledge/resolve an alert, or mark it a false alarm
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func, or_, update

from backend import falsealarms, notify
from backend.answers import answer_fields, is_added_role, roles_for, visible_events
from backend.auth import get_current_user
from backend.database import get_db, Event, Household
from backend.escalation import is_escalated
from backend.routes.admin import write_log
from backend.routes.devices import device_info
from backend.routes.ws import manager
from backend.routes import listen
from backend.routes.dispatch import _CATEGORY_ROLES

router = APIRouter()


@router.get("/events", summary="List emergency events")
async def list_events(
    outcome:  Optional[str] = Query(None, description="Filter by outcome (activated/cancelled)"),
    category: Optional[str] = Query(None, description="Filter by category (fire/health/danger)"),
    limit:    int            = Query(100, le=500, description="Max rows to return"),
    user:     dict           = Depends(get_current_user),
    db:       AsyncSession   = Depends(get_db),
):
    stmt = (select(Event, Household).outerjoin(Household, Event.household_id == Household.id)
            .where(*visible_events(user["role"])))   # enforced here, not in the browser
    if outcome:
        if "," in outcome:
            stmt = stmt.where(Event.outcome.in_(outcome.split(",")))
        else:
            stmt = stmt.where(Event.outcome == outcome)
    if category:
        # "danger" and "police" are the same service (both route to police responders).
        wanted = ("police", "danger") if category in ("police", "danger") else (category,)
        match = Event.category.in_(wanted)
        answer = {"fire": "fire", "health": "medical"}.get(category)
        if answer:     # incidents an answer brought in for this service
            match = or_(match, Event.answer_situation == answer)
        stmt = stmt.where(match)
    stmt = stmt.order_by(Event.created_at.desc(), Event.id.desc()).limit(limit)

    result = await db.execute(stmt)
    rows = result.all()
    helpers = await notify.helpers(db, [e.id for e, _ in rows])
    false_alarms = await falsealarms.recent(db, [e for e, _ in rows])

    return [
        {
            "id": e.id,
            "timestamp": e.timestamp,
            "keyword": e.keyword,
            "clap_count": e.clap_count,
            "category": e.category,
            "modifier_phrase": e.modifier_phrase,
            "outcome": e.outcome,
            "escalated": is_escalated(e.outcome, e.created_at),
            "household_id": e.household_id,
            "dispatch_text": e.dispatch_text,
            "responder_name": e.responder_name,
            "responded_at": e.responded_at,
            "responder_notes": e.responder_notes,
            **answer_fields(e),
            "helpers": helpers.get(e.id, []),
            "false_alarms_30d": false_alarms.get(e.id, 0),
            "created_at": e.created_at.isoformat() if e.created_at else None,
            "device": device_info(h) if h else None,
            "location": {
                "lat": h.lat,
                "lng": h.lng,
                "address": h.address,
                "owner_name": h.owner_name,
                "phone": h.phone
            } if h else None
        } for e, h in rows
    ]


@router.get("/events/stats", summary="Aggregate event counts")
async def event_stats(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    visible = visible_events(user["role"])   # a responder's counts cover their own alerts

    async def count(*where) -> int:
        stmt = select(func.count(Event.id)).where(*visible, *where)
        return (await db.execute(stmt)).scalar() or 0

    total = await count()
    activated = await count(Event.outcome == "activated")
    cancelled = await count(Event.outcome == "cancelled")
    false_alarm = await count(Event.outcome == "false_alarm")
    # A false alarm is neither pending nor a normal response, even if a unit had accepted it.
    was_answered = (Event.responded_at != None) & (Event.outcome != "false_alarm")  # noqa: E711
    responded = await count(was_answered)
    # outcome moves activated -> acknowledged -> resolved, so "pending" (nobody
    # has responded yet) is exactly the events still in the "activated" state.
    pending   = activated

    # Average trigger-to-acknowledgement latency, in seconds (ties to the SRS
    # hypothesis target of <= 8s response time in 95% of trials).
    rows = (await db.execute(
        select(Event.timestamp, Event.responded_at).where(*visible, was_answered)
    )).all()

    def _parse(ts: str):
        try:
            t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        except Exception:
            return None

    deltas = []
    for ts, responded_at in rows:
        t0, t1 = _parse(ts), _parse(responded_at)
        if t0 and t1:
            try:
                deltas.append((t1 - t0).total_seconds())
            except TypeError:   # defensive: mixed naive/aware legacy rows
                continue
    avg_response_seconds = round(sum(deltas) / len(deltas), 1) if deltas else None

    return {
        "total":     total,
        "activated": activated,
        "cancelled": cancelled,
        "responded": responded,
        "pending":   pending,
        "false_alarm": false_alarm,
        "avg_response_seconds": avg_response_seconds,
    }


@router.patch("/events/{event_id}/status", summary="Update event status")
async def update_event_status(
    event_id: int,
    status_update: dict,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    new_status = status_update.get("status")
    if new_status not in ("acknowledged", "resolved", "false_alarm"):
        raise HTTPException(status_code=400,
                            detail="status must be 'acknowledged', 'resolved' or 'false_alarm'")

    event = (await db.execute(select(Event).where(Event.id == event_id))).scalars().first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    # Only a responder for this event's category (or an admin) may act on it.
    is_admin = user["role"] == "admin"
    if event.category in _CATEGORY_ROLES:
        allowed = roles_for(event) if event.answer_situation else _CATEGORY_ROLES[event.category]
    else:   # unsorted: every service was alerted, so any of them may take it
        allowed = sorted({role for roles in _CATEGORY_ROLES.values() for role in roles})
    if not is_admin and user["role"] not in (allowed or []):
        # "general" incidents (no service of their own) are open to a service an answer named
        named = {"fire": "fire_responder", "medical": "health_responder"}.get(event.answer_situation or "")
        if user["role"] != named:
            raise HTTPException(status_code=403, detail="Not authorised for this event's category")

    if is_added_role(event, user["role"]):
        return await _accept_as_added(event, new_status, user, db)

    if new_status == "acknowledged":
        # Atomic compare-and-set: of two simultaneous acknowledgements exactly
        # one UPDATE matches outcome='activated'; the other gets no row -> 409.
        stmt = (
            update(Event)
            .where(Event.id == event_id, Event.outcome == "activated")
            .values(
                outcome="acknowledged",
                responder_name=user["username"],      # never trust the request body
                responded_at=datetime.now(timezone.utc).isoformat(),
            )
            .returning(Event.id)
        )
    elif new_status == "false_alarm":
        previous = event.outcome
        if previous not in ("activated", "acknowledged"):
            raise HTTPException(status_code=409, detail=f"Cannot mark a false alarm: the event is {previous}")
        # Once a unit has accepted it, only that responder (or an admin) may close it.
        if previous == "acknowledged" and not is_admin and event.responder_name != user["username"]:
            raise HTTPException(status_code=403,
                                detail=f"Acknowledged by {event.responder_name}; only they or an admin can close it")
        values = {"outcome": "false_alarm"}
        if previous == "activated":
            values["responder_name"] = user["username"]   # who closed it; responded_at stays empty
        notes = status_update.get("notes")
        if notes:
            values["responder_notes"] = notes
        # Compare-and-set on the state we checked, so a concurrent acknowledge wins cleanly.
        stmt = (
            update(Event)
            .where(Event.id == event_id, Event.outcome == previous,
                   Event.responder_name.is_not_distinct_from(event.responder_name))
            .values(**values)
            .returning(Event.id)
        )
    else:
        if event.outcome != "acknowledged":
            raise HTTPException(status_code=409, detail=f"Cannot resolve an event that is {event.outcome}")
        if not is_admin and event.responder_name != user["username"]:
            raise HTTPException(status_code=403,
                                detail=f"Acknowledged by {event.responder_name}; only they or an admin can resolve it")
        values = {"outcome": "resolved"}
        notes = status_update.get("notes")
        if notes:
            values["responder_notes"] = notes
        stmt = (
            update(Event)
            .where(Event.id == event_id, Event.outcome == "acknowledged",
                   Event.responder_name == event.responder_name)
            .values(**values)
            .returning(Event.id)
        )

    updated = (await db.execute(stmt)).first()
    if updated is None:
        await db.rollback()
        current = (await db.execute(select(Event).where(Event.id == event_id)
                                    .execution_options(populate_existing=True))).scalars().first()
        if current and current.outcome == "false_alarm":
            raise HTTPException(status_code=409, detail="This incident was already marked a false alarm")
        who = current.responder_name if current else None
        raise HTTPException(
            status_code=409,
            detail=f"Already {current.outcome if current else 'changed'} by {who or 'another unit'}",
        )
    await db.commit()
    await db.refresh(event)
    if new_status != "acknowledged":
        listen.end_event(event.id)
    if new_status == "false_alarm":
        write_log("INFO", "events", f"Event #{event_id} marked false alarm by {user['username']}")

    # Broadcast so every other responder of a matching role sees the change
    # live (otherwise only the acknowledging browser's local state updates).
    await manager.broadcast(
        {
            "type": "status_update",
            "id": event.id,
            "outcome": event.outcome,
            "responder_name": event.responder_name,
            "responded_at": event.responded_at,
        },
        roles=roles_for(event),
    )

    return {"status": "updated", "outcome": event.outcome, "responder": event.responder_name}


async def _accept_as_added(event: Event, new_status: str, user: dict, db: AsyncSession) -> dict:
    """A service brought in by an answer can accept for itself. It does not take the
    incident from the original service, and cannot close it."""
    if new_status != "acknowledged":
        raise HTTPException(status_code=403,
                            detail="Only the original service or an admin can close this incident")
    updated = (await db.execute(
        update(Event)
        .where(Event.id == event.id, Event.outcome.in_(("activated", "acknowledged")),
               Event.also_responder_name.is_(None))
        .values(also_responder_name=user["username"],
                also_responded_at=datetime.now(timezone.utc).isoformat())
        .returning(Event.id)
    )).first()
    if updated is None:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Already accepted by another unit, or closed")
    await db.commit()
    await db.refresh(event)
    write_log("INFO", "events", f"Event #{event.id} also accepted by {user['username']}")
    await manager.broadcast({"type": "answers", "id": event.id, **answer_fields(event)},
                            roles=roles_for(event))
    return {"status": "updated", "outcome": event.outcome, "responder": user["username"]}

