"""Telling the people around a home about its alert: one private link each.

Trusted people hear of every alert of their household. Approved community first
responders of the household's sector hear of health alerts.
"""
from __future__ import annotations

import hashlib
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from backend import database, sms
from backend.answers import also_category
from backend.database import AlertLink, CommunityResponder, Event, Household, TrustedPerson
from backend.settings import get_settings
from backend.syslog import write_log

log = logging.getLogger("mteas.notify")

OPEN = ("activated", "acknowledged")


def sector_key(sector: Optional[str]) -> str:
    """"Gasabo, Remera", "gasabo/remera" and "Gasabo - Remera" are the same place."""
    return " ".join(re.findall(r"\w+", (sector or "").casefold()))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def is_door(event: Event) -> bool:
    """Raised by the home's door sensor while it was watched, not by a person."""
    return (event.keyword or "").startswith("door:")


def is_health(event: Event) -> bool:
    return event.category == "health" or also_category(event.category, event.answer_situation) == "health"


async def _recipients(db: AsyncSession, event: Event, household: Household) -> list:
    """[(link column, person)] still to be told about this alert."""
    told = (await db.execute(select(AlertLink.trusted_id, AlertLink.volunteer_id)
                             .where(AlertLink.event_id == event.id))).all()
    trusted = (await db.execute(select(TrustedPerson)
                                .where(TrustedPerson.household_id == household.id))).scalars().all()
    out = [("trusted_id", p) for p in trusted if p.id not in {t for t, _ in told}]
    key = sector_key(household.sector)
    if key and is_health(event):
        approved = (await db.execute(select(CommunityResponder)
                                     .where(CommunityResponder.status == "approved"))).scalars().all()
        out += [("volunteer_id", v) for v in approved
                if sector_key(v.sector) == key and v.id not in {v_id for _, v_id in told}]
    return out


async def alert_people(event_id: int) -> None:
    """Safe to call again: whoever already has a link is skipped. Never raises."""
    try:
        async with database.async_session() as db:
            event = (await db.execute(select(Event).where(Event.id == event_id))).scalars().first()
            if not event or event.outcome not in OPEN or event.household_id is None:
                return
            household = await db.get(Household, event.household_id)
            if not household:
                return
            cfg = get_settings()
            owner = household.owner_name
            what = (f"the door of {owner}'s home was opened while it was watched. "
                    "It may not be a break-in." if is_door(event) else f"{owner} needs help.")
            expires = datetime.now(timezone.utc) + timedelta(minutes=cfg.link_minutes)
            # plain values: a rollback below would expire the loaded rows
            todo = [(column, p.id, p.phone) for column, p in await _recipients(db, event, household)]
            for column, person_id, phone in todo:
                token = secrets.token_urlsafe(32)
                db.add(AlertLink(event_id=event_id, token_hash=hash_token(token), expires_at=expires,
                                 **{column: person_id}))
                try:
                    await db.commit()
                    # after "#": the token never reaches a web server's access log or a Referer
                    await sms.get_provider().send(
                        phone, f"MTEAS: {what} {cfg.effective_app_url}/a#{token} "
                               "This is not an official emergency service.")
                    write_log("INFO", "people", f"Event #{event_id}: message queued to {sms.mask_phone(phone)}")
                except Exception as exc:     # one bad number must not stop the others
                    await db.rollback()
                    write_log("WARN", "people", f"Event #{event_id}: could not message "
                                                f"{sms.mask_phone(phone)} ({type(exc).__name__})")
                    await db.execute(AlertLink.__table__.delete().where(AlertLink.token_hash == hash_token(token)))
                    await db.commit()
    except Exception:
        log.exception("telling the people around the home failed for event %s", event_id)


async def helpers(db: AsyncSession, event_ids: list) -> dict:
    """{event_id: [{id, name, kind, response}]} for the responder screen and the home. No phones."""
    if not event_ids:
        return {}
    out: dict = {}
    for model, column, kind in ((TrustedPerson, AlertLink.trusted_id, "trusted"),
                                (CommunityResponder, AlertLink.volunteer_id, "volunteer")):
        rows = (await db.execute(
            select(AlertLink.id, AlertLink.event_id, AlertLink.response, model.name)
            .join(model, column == model.id)
            .where(AlertLink.event_id.in_(event_ids))
            .order_by(AlertLink.id))).all()
        for link_id, event_id, response, name in rows:
            out.setdefault(event_id, []).append(
                {"id": link_id, "name": name, "kind": kind, "response": response})
    return out


async def summary(db: AsyncSession, event_id: int) -> Optional[dict]:
    """What the home is told; None if nobody was messaged."""
    everyone = (await helpers(db, [event_id])).get(event_id)
    if not everyone:
        return None
    return {"told": len(everyone), "simulated": sms.get_provider().simulated,
            "going": [{"id": h["id"], "name": h["name"], "kind": h["kind"]}
                      for h in everyone if h["response"] == "going"]}
