"""Responders and admin see a home device that is on battery or silent.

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

from test_api import DEV_TOKEN, _dispatch, _login, _reset  # noqa: E402  (sets DATABASE_URL first)

from backend import database, ratelimit  # noqa: E402
from backend.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    database.engine.sync_engine.dispose(close=False)   # pooled by an earlier module's loop
    asyncio.run(_reset())
    with TestClient(app) as c:
        yield c
    database.engine.sync_engine.dispose(close=False)   # for the next module


def _beat(client, **body):
    return client.post("/api/devices/heartbeat", json={"device_id": DEV_TOKEN, **body})


def test_power_reaches_admin_and_the_responder_of_an_alert(client):
    ratelimit.reset()
    admin = _login(client, "admin", "admin123")
    police = _login(client, "responder_police", "police123")

    def home():
        return client.get("/api/admin/households", headers=admin).json()[0]

    assert _beat(client, power="battery").status_code == 200
    assert (home()["power"], home()["status"]) == ("battery", "online")

    event_id = _dispatch(client, category="police").json()["id"]

    def device():
        events = client.get("/api/events", headers=police).json()
        return next(e for e in events if e["id"] == event_id)["device"]

    assert (device()["power"], device()["status"]) == ("battery", "online")
    _beat(client, power="battery_low")
    assert device()["power"] == "battery_low"

    async def go_quiet():
        async with database.async_session() as db:
            await db.execute(update(database.Household).values(
                last_seen=datetime.now(timezone.utc) - timedelta(hours=1)))
            await db.commit()
        await database.engine.dispose()
    database.engine.sync_engine.dispose(close=False)
    asyncio.run(go_quiet())
    database.engine.sync_engine.dispose(close=False)
    assert device()["status"] == "offline"

    # an older device, or one that can not tell, says nothing: no stale claim is kept
    assert _beat(client).status_code == 200
    assert home()["power"] is None
    assert _beat(client, power="nonsense").status_code == 200
    assert home()["power"] is None
