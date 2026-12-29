"""Admin-only management routes.

GET  /api/admin/users              – list all user accounts
POST /api/admin/users              – create a new responder
PATCH /api/admin/users/{id}        – toggle active/inactive
GET  /api/admin/config             – read app config summary
GET  /api/admin/logs               – structured system log entries
GET  /api/admin/analytics/trend    – per-day activated-alert counts (zero-filled)
GET  /api/admin/analytics/workload – per-responder acknowledged/resolved counts and latency
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import mean, median
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import delete, func, update

from backend.auth import get_current_user
from backend.database import get_db, User, Household, Event, _hash_password
from backend.routes.devices import device_status
from backend.settings import get_settings

router = APIRouter()


def _require_admin(user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return user


# ── Users ──────────────────────────────────────────────────────────────────

@router.get("/users", summary="List all user accounts")
async def list_users(
    _admin = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User))
    users = result.scalars().all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "role": u.role,
            "is_active": bool(u.is_active),
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]


VALID_USER_ROLES = {"health_responder", "police_responder", "fire_responder", "admin"}


class CreateUserBody(BaseModel):
    username: str
    password: str
    role: str  # health_responder | police_responder | fire_responder | admin


@router.post("/users", summary="Create a new user account", status_code=status.HTTP_201_CREATED)
async def create_user(
    body: CreateUserBody,
    _admin = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
):
    if body.role not in VALID_USER_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role")
    if len(body.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    existing = (await db.execute(select(User).where(User.username == body.username))).scalars().first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")
    user = User(username=body.username, password_hash=_hash_password(body.password), role=body.role)
    db.add(user)
    await db.commit()
    return {"status": "created", "username": body.username, "role": body.role}


@router.patch("/users/{user_id}", summary="Toggle user active/inactive")
async def toggle_user(
    user_id: int,
    _admin = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
):
    user = (await db.execute(select(User).where(User.id == user_id))).scalars().first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_active = 0 if user.is_active else 1
    await db.commit()
    return {"status": "updated", "user_id": user_id, "is_active": bool(user.is_active)}


# ── Households ─────────────────────────────────────────────────────────────

@router.get("/households", summary="List all registered households (admin)")
async def list_households(
    _admin = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Household))
    houses = result.scalars().all()
    return [
        {
            "id": h.id,
            "owner_name": h.owner_name,
            "address": h.address,
            "lat": h.lat,
            "lng": h.lng,
            "phone": h.phone,
            "device_token": h.device_token,
            "sector": h.sector,
            "created_at": h.created_at.isoformat() if h.created_at else None,
            **device_status(h.last_seen),
        }
        for h in houses
    ]


class UpdateHouseholdBody(BaseModel):
    owner_name: Optional[str] = None
    address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    phone: Optional[str] = None
    sector: Optional[str] = None


@router.patch("/households/{household_id}", summary="Edit a household record")
async def update_household(
    household_id: int,
    body: UpdateHouseholdBody,
    _admin = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
):
    household = (await db.execute(select(Household).where(Household.id == household_id))).scalars().first()
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(household, field, value)
    await db.commit()
    return {"status": "updated", "id": household_id}


@router.delete("/households/{household_id}", summary="Delete a household record")
async def delete_household(
    household_id: int,
    _admin = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
):
    household = (await db.execute(select(Household).where(Household.id == household_id))).scalars().first()
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    # Preserve event history — detach rather than cascade-delete their events.
    await db.execute(update(Event).where(Event.household_id == household_id).values(household_id=None))
    await db.delete(household)
    await db.commit()
    return {"status": "deleted", "id": household_id}


# ── Danger Zone ──────────────────────────────────────────────────────────────

@router.post("/reset-events", summary="Delete all emergency event records")
async def reset_events(
    _admin = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(delete(Event))
    await db.commit()
    return {"status": "reset", "deleted_count": result.rowcount}


@router.post("/wipe-households", summary="Delete all registered households")
async def wipe_households(
    _admin = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
):
    # Detach events from the households being removed so event history survives.
    await db.execute(update(Event).values(household_id=None))
    result = await db.execute(delete(Household))
    await db.commit()
    return {"status": "wiped", "deleted_count": result.rowcount}


# ── Config ─────────────────────────────────────────────────────────────────

@router.get("/config", summary="Read application config summary")
async def get_config(_admin = Depends(_require_admin)):
    db_url = get_settings().effective_database_url
    # Mask password in URL for display
    safe_url = db_url
    try:
        from urllib.parse import urlparse, urlunparse
        p = urlparse(db_url)
        safe_url = urlunparse(p._replace(netloc=f"{p.username}:***@{p.hostname}:{p.port or 5432}"))
    except Exception:
        pass

    from backend.main import _cors_origins   # lazy: main imports this module
    return {
        "app_version": "1.0.0",
        "database_url": safe_url,
        "cors_origins": _cors_origins(),
        "jwt_algorithm": "HS256",
        "server_time_utc": datetime.now(timezone.utc).isoformat(),
        "environment": get_settings().env,
    }


# ── Logs ───────────────────────────────────────────────────────────────────
# write_log() lives in backend.syslog (queued, persisted in Postgres, with an
# in-memory fallback). Re-exported here so existing imports keep working.
from backend import syslog
from backend.syslog import write_log  # noqa: F401,E402


@router.get("/logs", summary="Return structured system log entries")
async def get_logs(
    severity: Optional[str] = None,
    _admin = Depends(_require_admin),
):
    """Newest first, at most 500 entries."""
    return await syslog.read_logs(severity)


# ── Analytics ──────────────────────────────────────────────────────────────

def _parse_iso(value) -> Optional[datetime]:
    """Parse an ISO-8601 string defensively; naive values are taken as UTC."""
    if not value or not isinstance(value, str):
        return None
    try:
        t = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


@router.get("/analytics/trend", summary="Per-day activated-alert counts")
async def analytics_trend(
    days: int = Query(14, description="Number of UTC days ending today (clamped to 1..90)"),
    _admin = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Alerts that were activated (any outcome except 'cancelled' or 'false_alarm'), bucketed by
    the UTC day of events.created_at. Zero-filled, oldest day first."""
    days = max(1, min(90, days))
    today = datetime.now(timezone.utc).date()
    first = today - timedelta(days=days - 1)
    start = datetime(first.year, first.month, first.day, tzinfo=timezone.utc)

    rows = (await db.execute(
        select(Event.created_at, Event.category)
        .where(Event.created_at >= start, Event.outcome.not_in(("cancelled", "false_alarm")))
    )).all()

    buckets = {first + timedelta(days=i): {} for i in range(days)}
    for created_at, category in rows:
        if created_at is None:
            continue
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        bucket = buckets.get(created_at.astimezone(timezone.utc).date())
        if bucket is not None:       # ignore anything created after "today" (clock skew)
            cat = category or "unknown"
            bucket[cat] = bucket.get(cat, 0) + 1

    series = [
        {"date": d.isoformat(), "count": sum(by_cat.values()), "by_category": by_cat}
        for d, by_cat in buckets.items()
    ]
    false_alarms = (await db.execute(
        select(func.count(Event.id)).where(Event.created_at >= start, Event.outcome == "false_alarm")
    )).scalar() or 0
    return {"days": days, "total": sum(p["count"] for p in series), "series": series,
            "false_alarms": false_alarms}


@router.get("/analytics/workload", summary="Per-responder workload and response latency")
async def analytics_workload(
    _admin = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
):
    """For each responder_name: `acknowledged` = events they acknowledged
    (including ones since resolved), `resolved` = those now resolved, and the
    median/mean seconds from created_at to responded_at. Rows whose
    responded_at does not parse (or precedes creation) are left out of the
    latency figures only. Latency is null when no row qualifies."""
    rows = (await db.execute(
        select(Event.responder_name, Event.outcome, Event.created_at, Event.responded_at)
        .where(Event.responder_name != None, Event.outcome.in_(("acknowledged", "resolved")))  # noqa: E711
    )).all()

    stats: dict = {}
    for name, outcome, created_at, responded_at in rows:
        s = stats.setdefault(name, {"acknowledged": 0, "resolved": 0, "lat": []})
        s["acknowledged"] += 1
        if outcome == "resolved":
            s["resolved"] += 1
        t1 = _parse_iso(responded_at)
        if t1 is None or created_at is None:
            continue
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        delta = (t1 - created_at).total_seconds()
        if delta >= 0:
            s["lat"].append(delta)

    out = [
        {
            "responder": name,
            "acknowledged": s["acknowledged"],
            "resolved": s["resolved"],
            "median_response_seconds": round(median(s["lat"]), 1) if s["lat"] else None,
            "mean_response_seconds": round(mean(s["lat"]), 1) if s["lat"] else None,
        }
        for name, s in stats.items()
    ]
    out.sort(key=lambda r: (-r["acknowledged"], r["responder"]))
    return out
