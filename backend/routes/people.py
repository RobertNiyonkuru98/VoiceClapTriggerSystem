"""People around the home: trusted people, community first responders, their links.

/api/devices/people...   the household only (X-Device-Token): choose and remove trusted people
/api/link/view|respond   anyone holding one alert's link; no login, that alert only
/api/community/signup    a volunteer asks to join; nothing is sent to them until approved
/api/admin/community...  approve or suspend volunteers; the simulated SMS outbox (demo)
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from backend import notify, sms
from backend.answers import roles_for
from backend.auth import require_admin
from backend.database import (AlertLink, CommunityResponder, Event, Household, TrustedPerson,
                              get_db)
from backend.ratelimit import limit
from backend.routes.devices import _device_household
from backend.routes.ws import manager
from backend.settings import get_settings
from backend.syslog import write_log

router = APIRouter()

TRUSTED_CAP = 5
_PHONE = re.compile(r"^\+?\d{9,15}$")


def clean_phone(value: str) -> str:
    phone = re.sub(r"[\s\-().]", "", value)
    if not _PHONE.match(phone):
        raise ValueError("Enter a phone number with 9 to 15 digits")
    return phone


def clean_text(value: str) -> str:
    """One line, no control characters, so a name cannot rewrite a message."""
    value = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    if not value:
        raise ValueError("Cannot be empty")
    return value


class _Person(BaseModel):
    name: str = Field(max_length=60)
    phone: str = Field(max_length=30)

    _name = field_validator("name")(clean_text)
    _phone = field_validator("phone")(clean_phone)


# ── The household's own people ─────────────────────────────────────────────

class NewTrusted(_Person):
    relation: str = Field(max_length=40)
    share_address: bool = False

    _relation = field_validator("relation")(clean_text)


class HomeSettings(BaseModel):
    sector: Optional[str] = Field(default=None, max_length=80)
    share_address_with_volunteers: Optional[bool] = None


async def _people(household: Household, db: AsyncSession) -> dict:
    rows = (await db.execute(select(TrustedPerson).where(TrustedPerson.household_id == household.id)
                             .order_by(TrustedPerson.id))).scalars().all()
    return {"cap": TRUSTED_CAP, "sector": household.sector,
            "share_address_with_volunteers": household.share_address_with_volunteers,
            "people": [{"id": p.id, "name": p.name, "phone": p.phone, "relation": p.relation,
                        "share_address": p.share_address} for p in rows]}


_device_limit = Depends(limit("people", "MTEAS_RL_PEOPLE", 30))


@router.get("/devices/people", dependencies=[_device_limit])
async def list_people(household: Household = Depends(_device_household), db: AsyncSession = Depends(get_db)):
    return await _people(household, db)


@router.post("/devices/people", status_code=201, dependencies=[_device_limit])
async def add_person(body: NewTrusted, household: Household = Depends(_device_household),
                     db: AsyncSession = Depends(get_db)):
    # the row lock makes two adds at once count each other
    await db.execute(select(Household.id).where(Household.id == household.id).with_for_update())
    count = (await db.execute(select(func.count(TrustedPerson.id))
                              .where(TrustedPerson.household_id == household.id))).scalar()
    if count >= TRUSTED_CAP:
        raise HTTPException(status_code=409, detail=f"You can choose at most {TRUSTED_CAP} people")
    db.add(TrustedPerson(household_id=household.id, **body.model_dump()))
    await db.commit()
    write_log("INFO", "people", f"Household #{household.id} added a trusted person")
    return await _people(household, db)


@router.delete("/devices/people/{person_id}", dependencies=[_device_limit])
async def remove_person(person_id: int, household: Household = Depends(_device_household),
                        db: AsyncSession = Depends(get_db)):
    """Their links stop working at once (the database removes them with the person)."""
    removed = None
    if 0 < person_id < 2**31:
        removed = (await db.execute(delete(TrustedPerson).where(
            TrustedPerson.id == person_id, TrustedPerson.household_id == household.id)
            .returning(TrustedPerson.id))).first()
    if not removed:
        raise HTTPException(status_code=404, detail="Person not found")
    await db.commit()
    write_log("INFO", "people", f"Household #{household.id} removed a trusted person")
    return await _people(household, db)


@router.patch("/devices/people/settings", dependencies=[_device_limit])
async def home_settings(body: HomeSettings, household: Household = Depends(_device_household),
                        db: AsyncSession = Depends(get_db)):
    if body.sector is not None:
        household.sector = " ".join(body.sector.split()) or None
    if body.share_address_with_volunteers is not None:
        household.share_address_with_volunteers = body.share_address_with_volunteers
    await db.commit()
    return await _people(household, db)


# ── One alert's link ───────────────────────────────────────────────────────

class LinkToken(BaseModel):
    token: str = Field(max_length=200)     # in the body: never in an access log


class LinkAnswer(LinkToken):
    response: Literal["going", "cant"]


_NOT_VALID = "This link is not valid or has expired"


async def _open_link(token: str, db: AsyncSession):
    """(link, event, household, person, share_address). Unknown, expired, removed and
    suspended all look the same from outside."""
    link = (await db.execute(select(AlertLink).where(
        AlertLink.token_hash == notify.hash_token(token)))).scalars().first()
    if link and link.expires_at > datetime.now(timezone.utc):
        event = await db.get(Event, link.event_id)
        household = await db.get(Household, event.household_id) if event and event.household_id else None
        if household:
            if link.trusted_id is not None:
                person = await db.get(TrustedPerson, link.trusted_id)
                if person and person.household_id == household.id:
                    return link, event, household, person, person.share_address
            else:
                person = await db.get(CommunityResponder, link.volunteer_id)
                if person and person.status == "approved":
                    return link, event, household, person, household.share_address_with_volunteers
    raise HTTPException(status_code=404, detail=_NOT_VALID)


def _page(link, event, household, person, share_address) -> dict:
    status = {"activated": "open", "acknowledged": "accepted", "resolved": "closed",
              "false_alarm": "false_alarm"}.get(event.outcome, "closed")
    if event.outcome == "activated" and event.also_responded_at:
        status = "accepted"
    live = status in ("open", "accepted")
    return {"status": status, "you": person.name,
            "kind": "trusted" if link.trusted_id is not None else "volunteer",
            # a closed alert tells nothing more about the home
            "who": household.owner_name if live else None,
            # a sensor, not a person, raised it: the page must not say "needs help"
            **({"door": True} if live and notify.is_door(event) else {}),
            "address": household.address if live and share_address else None,
            "raised_at": event.timestamp, "expires_at": link.expires_at.isoformat(),
            "response": link.response}


@router.post("/link/view", dependencies=[Depends(limit("link_view", "MTEAS_RL_LINK", 60))])
async def view_link(body: LinkToken, response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return _page(*await _open_link(body.token, db))


@router.post("/link/respond", dependencies=[Depends(limit("link_respond", "MTEAS_RL_LINK_RESPOND", 20))])
async def answer_link(body: LinkAnswer, response: Response, db: AsyncSession = Depends(get_db)):
    """Saying the same thing again changes nothing; changing one's mind is allowed while open."""
    response.headers["Cache-Control"] = "no-store"
    link, event, household, person, share = await _open_link(body.token, db)
    if event.outcome not in notify.OPEN:
        raise HTTPException(status_code=409, detail="This alert is closed")
    if link.response != body.response:
        link.response, link.responded_at = body.response, datetime.now(timezone.utc)
        await db.commit()
        write_log("INFO", "people", f"Event #{event.id}: link #{link.id} answered {body.response}")
        everyone = (await notify.helpers(db, [event.id])).get(event.id, [])
        await manager.broadcast({"type": "helpers", "id": event.id, "helpers": everyone},
                                roles=roles_for(event))
    return _page(link, event, household, person, share)


# ── Community first responders ─────────────────────────────────────────────

class Volunteer(_Person):
    sector: str = Field(max_length=80)

    @field_validator("sector")
    @classmethod
    def _sector(cls, v: str) -> str:
        v = clean_text(v)
        if not notify.sector_key(v):
            raise ValueError("Enter your district and sector")
        return v


@router.post("/community/signup", dependencies=[Depends(limit("signup", "MTEAS_RL_SIGNUP", 10))])
async def volunteer_signup(body: Volunteer, db: AsyncSession = Depends(get_db)):
    # The same answer for a number already known, so nobody can test who is registered.
    known = (await db.execute(select(CommunityResponder.id)
                              .where(CommunityResponder.phone == body.phone))).first()
    if not known:
        db.add(CommunityResponder(**body.model_dump()))
        try:
            await db.commit()
        except IntegrityError:          # the same request twice at once
            await db.rollback()
        else:
            write_log("INFO", "people", "A community first responder asked to join")
    return {"status": "pending"}


@router.get("/admin/community")
async def list_volunteers(_admin=Depends(require_admin), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(CommunityResponder).order_by(CommunityResponder.id))).scalars().all()
    return [{"id": v.id, "name": v.name, "phone": v.phone, "sector": v.sector, "status": v.status}
            for v in rows]


class VolunteerStatus(BaseModel):
    status: Literal["approved", "suspended"]


@router.patch("/admin/community/{volunteer_id}")
async def set_volunteer(volunteer_id: int, body: VolunteerStatus, _admin=Depends(require_admin),
                        db: AsyncSession = Depends(get_db)):
    updated = (await db.execute(update(CommunityResponder).where(CommunityResponder.id == volunteer_id)
                                .values(status=body.status).returning(CommunityResponder.id))).first()
    if not updated:
        raise HTTPException(status_code=404, detail="Not found")
    await db.commit()
    write_log("INFO", "people", f"Community first responder #{volunteer_id} {body.status}")
    return {"id": volunteer_id, "status": body.status}


@router.delete("/admin/community/{volunteer_id}")
async def remove_volunteer(volunteer_id: int, _admin=Depends(require_admin),
                           db: AsyncSession = Depends(get_db)):
    removed = (await db.execute(delete(CommunityResponder).where(CommunityResponder.id == volunteer_id)
                                .returning(CommunityResponder.id))).first()
    if not removed:
        raise HTTPException(status_code=404, detail="Not found")
    await db.commit()
    return {"id": volunteer_id, "status": "removed"}


@router.get("/admin/sms-outbox")
async def sms_outbox(_admin=Depends(require_admin)):
    """Demo only. 404 in production unless MTEAS_SMS_OUTBOX=1: the messages hold live links."""
    provider = sms.get_provider()
    if not get_settings().outbox_visible or not isinstance(provider, sms.FakeSmsProvider):
        raise HTTPException(status_code=404, detail="Not available")
    return {"simulated": True, "messages": list(reversed(provider.outbox))}
