"""Device heartbeat - lets the admin console show which wall devices are online.

POST /api/devices/heartbeat  {"device_id": "<device_token>"}
Devices call it about once a minute; a dispatch also counts as "seen".

GET /api/devices/me   header  X-Device-Token: <device_token>
Read-only identity check for the device UI ("which household am I linked to?").
It never updates last_seen and never returns the token or any contact details.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from backend.database import get_db, Household
from backend.ratelimit import limit
from backend.settings import get_settings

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
