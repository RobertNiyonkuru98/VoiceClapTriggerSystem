"""Responders see how many false alarms a home had in the last 30 days. It informs only.

Needs TEST_DATABASE_URL (the database is dropped and recreated).
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import update  # noqa: E402

from test_api import DEV_TOKEN, _login, _reset  # noqa: E402  (first: it points at the test database)
from backend import database, ratelimit  # noqa: E402
from backend.main import app  # noqa: E402

OTHER_TOKEN = "dev_other_456"


async def _add_other_household():
    async with database.async_session() as db:
        db.add(database.Household(owner_name="Other", address="x", lat=0.0, lng=0.0,
                                  phone="0", device_token=OTHER_TOKEN))
        await db.commit()


async def _age(event_id, days):
    async with database.async_session() as db:
        await db.execute(update(database.Event).where(database.Event.id == event_id)
                         .values(created_at=datetime.now(timezone.utc) - timedelta(days=days)))
        await db.commit()


@pytest.fixture(scope="module")
def client():
    database.engine.sync_engine.dispose(close=False)    # connections of an earlier module's loop
    asyncio.run(_reset())
    with TestClient(app) as c:
        c.portal.call(_add_other_household)
        yield c


def _raise(client, token=DEV_TOKEN):
    ratelimit.reset()
    r = client.post("/api/dispatch", json={"keyword": "button", "category": "danger", "device_id": token})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _false_alarm(client, event_id, token=DEV_TOKEN):
    r = client.post(f"/api/devices/alerts/{event_id}/false-alarm", headers={"X-Device-Token": token})
    assert r.status_code == 200, r.text


def test_count_of_the_last_30_days_for_that_home_only(client):
    police = _login(client, "responder_police", "police123")
    counts = lambda: {e["id"]: e["false_alarms_30d"]
                      for e in client.get("/api/events", headers=police).json()}

    old, recent, another = _raise(client), _raise(client), _raise(client)
    for event_id in (old, recent, another):
        _false_alarm(client, event_id)
    client.portal.call(_age, old, 31)
    client.portal.call(_age, another, 29)
    elsewhere = _raise(client, OTHER_TOKEN)

    with client.websocket_connect("/ws/responder") as ws:
        ws.send_json({"type": "auth", "token": police["Authorization"].split()[1]})
        assert ws.receive_json()["type"] == "auth_ok"
        current = _raise(client)
        alert = ws.receive_json()
        assert alert["id"] == current and alert["false_alarms_30d"] == 2

    seen = counts()
    assert seen[current] == 2
    assert seen[elsewhere] == 0
    assert seen[recent] == 1            # a false alarm does not count itself


def test_the_home_is_never_blocked_or_moved_down(client):
    police = _login(client, "responder_police", "police123")
    for _ in range(5):
        _false_alarm(client, _raise(client))
    mine, other = _raise(client), _raise(client, OTHER_TOKEN)
    rows = client.get("/api/events?outcome=activated", headers=police).json()
    order = [e["id"] for e in rows]
    assert order.index(other) < order.index(mine)        # newest first, as for any home
    r = client.patch(f"/api/events/{mine}/status", json={"status": "acknowledged"}, headers=police)
    assert r.status_code == 200
