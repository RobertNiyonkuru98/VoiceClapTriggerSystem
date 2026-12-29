"""A door opened while the home is watched: police, trusted people, and what they are told.

Needs TEST_DATABASE_URL (the database is dropped and recreated).
"""
import asyncio
import os

import pytest

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402

from test_api import DEV_TOKEN, _dispatch, _login, _reset  # noqa: E402  (sets DATABASE_URL first)

from backend import database, ratelimit, sms  # noqa: E402
from backend.main import app  # noqa: E402

HOME = {"X-Device-Token": DEV_TOKEN}
DOOR = {"keyword": "door:away", "clap_count": 0, "category": "police",
        "dispatch_text": "Door opened while watched (household away)."}


@pytest.fixture(scope="module")
def client():
    database.engine.sync_engine.dispose(close=False)   # pooled by an earlier module's loop
    asyncio.run(_reset())
    with TestClient(app) as c:
        yield c
    database.engine.sync_engine.dispose(close=False)   # for the next module


def test_police_and_trusted_people_are_told_it_was_the_door(client, monkeypatch):
    monkeypatch.delenv("ENV", raising=False)
    ratelimit.reset()
    person = {"name": "Grace", "phone": "+250 788 111 222", "relation": "sister"}
    assert client.post("/api/devices/people", json=person, headers=HOME).status_code == 201
    outbox = sms.get_provider().outbox
    outbox.clear()

    event_id = _dispatch(client, **DOOR).json()["id"]

    police = _login(client, "responder_police", "police123")
    seen = {e["id"]: e for e in client.get("/api/events", headers=police).json()}
    assert seen[event_id]["keyword"] == "door:away"
    fire = _login(client, "responder_fire", "fire123")
    assert event_id not in [e["id"] for e in client.get("/api/events", headers=fire).json()]

    assert len(outbox) == 1
    text = outbox[0]["text"]
    assert "was opened while it was watched" in text
    assert "needs help" not in text
    token = text.split("/a#")[1].split()[0]
    assert client.post("/api/link/view", json={"token": token}).json().get("door") is True

    # the existing false-alarm handling applies
    r = client.post(f"/api/devices/alerts/{event_id}/false-alarm", headers=HOME)
    assert r.status_code == 200, r.text
    closed = client.post("/api/link/view", json={"token": token}).json()
    assert (closed["status"], "door" in closed) == ("false_alarm", False)


def test_a_persons_alert_is_not_called_a_door(client, monkeypatch):
    monkeypatch.delenv("ENV", raising=False)
    ratelimit.reset()
    outbox = sms.get_provider().outbox
    outbox.clear()
    _dispatch(client, keyword="button", category="danger")
    assert "needs help" in outbox[0]["text"]
    token = outbox[0]["text"].split("/a#")[1].split()[0]
    assert client.post("/api/link/view", json={"token": token}).json().get("door") is None
