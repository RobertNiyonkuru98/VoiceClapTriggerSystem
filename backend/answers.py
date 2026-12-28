"""Which extra service an answer brings in, and who hears about a change.

The alert's own category never changes. A "fire" or "medical" answer ADDS that
service; the original one keeps the incident.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import or_

from backend.database import Event
from backend.routes.ws import CATEGORY_ROLES

_ADDS = {"fire": "fire", "medical": "health"}      # answer -> category of the added service


def also_category(category: Optional[str], situation: Optional[str]) -> Optional[str]:
    added = _ADDS.get(situation or "")
    if not added or CATEGORY_ROLES[added] == CATEGORY_ROLES.get(category or ""):
        return None
    return added


def roles_for(event) -> Optional[list]:
    """Responder roles to notify about this event; None = everyone."""
    primary = CATEGORY_ROLES.get(event.category or "")
    if not primary:
        return None
    added = also_category(event.category, event.answer_situation)
    return primary + (CATEGORY_ROLES[added] if added else [])


def is_added_role(event, role: str) -> bool:
    """True if `role` only sees this incident because of an answer (there is an original service)."""
    primary = CATEGORY_ROLES.get(event.category or "")
    added = also_category(event.category, event.answer_situation)
    return bool(primary and added and role not in primary and role in CATEGORY_ROLES[added])


# A "cancelled" record (or any unknown outcome) never rang a console.
_ALERTED_OUTCOMES = ("activated", "acknowledged", "resolved", "false_alarm")


def visible_events(role: str) -> list:
    """WHERE clauses that limit a query to the alerts `role` was alerted to (the
    same rule as roles_for): its own category, an answer that added it, or
    unsorted. Admins are not limited."""
    if role == "admin":
        return []
    mine = [c for c, roles in CATEGORY_ROLES.items() if role in roles]
    if not mine:
        return [Event.id.is_(None)]           # unknown role: nothing
    answers = [answer for answer, category in _ADDS.items() if category in mine]
    return [
        Event.outcome.in_(_ALERTED_OUTCOMES),
        or_(Event.category.is_(None), Event.category.not_in(list(CATEGORY_ROLES)),
            Event.category.in_(mine), Event.answer_situation.in_(answers)),
    ]


def answer_fields(event) -> dict:
    return {"answer_hurt": event.answer_hurt, "answer_situation": event.answer_situation,
            "also_category": also_category(event.category, event.answer_situation),
            "also_responder_name": event.also_responder_name,
            "also_responded_at": event.also_responded_at}
