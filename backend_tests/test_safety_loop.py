"""Safety loop: button alerts, device status / false alarm, escalation, stats.

Needs TEST_DATABASE_URL (the database is dropped and recreated).
"""
import asyncio
import contextlib
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select, update  # noqa: E402

from backend import database, escalation, ratelimit  # noqa: E402
from backend.main import app  # noqa: E402
from test_api import DEV_TOKEN, _login, _reset  # noqa: E402

OTHER_TOKEN = "dev_other_456"
MINE = {"X-Device-Token": DEV_TOKEN}
OTHER = {"X-Device-Token": OTHER_TOKEN}


async def _add_other_household():
    async with database.async_session() as db:
        db.add(database.Household(owner_name="Other", address="x", lat=0.0, lng=0.0,
                                  phone="0", device_token=OTHER_TOKEN))
        await db.commit()


@pytest.fixture(scope="module")
def client():
    asyncio.run(_reset())
    with TestClient(app) as c:
        c.portal.call(_add_other_household)
        yield c


@pytest.fixture(scope="module")
def admin(client):
    return _login(client, "admin", "admin123")


@pytest.fixture(scope="module")
def police(client):
    return _login(client, "responder_police", "police123")


@pytest.fixture(scope="module")
def fire(client):
    return _login(client, "responder_fire", "fire123")


@pytest.fixture(autouse=True)
def _no_limits():
    ratelimit.reset()


@contextlib.contextmanager
def _ws(client, headers):
    with client.websocket_connect("/ws/responder") as ws:
        ws.send_json({"type": "auth", "token": headers["Authorization"].split()[1]})
        assert ws.receive_json()["type"] == "auth_ok"
        yield ws


def _button(client, **over):
    body = {"keyword": "button", "clap_count": 0, "category": "danger",
            "outcome": "activated", "device_id": DEV_TOKEN}
    body.update(over)
    r = client.post("/api/dispatch", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _status(client, eid, headers=MINE):
    return client.get(f"/api/devices/alerts/{eid}", headers=headers)


def _false_alarm(client, eid, headers=MINE):
    return client.post(f"/api/devices/alerts/{eid}/false-alarm", headers=headers)


def _patch(client, eid, headers, status, **more):
    return client.patch(f"/api/events/{eid}/status", json={"status": status, **more}, headers=headers)


def _listed(client, headers, eid, query=""):
    rows = client.get(f"/api/events?limit=500{query}", headers=headers).json()
    return next((r for r in rows if r["id"] == eid), None)


async def _last_seen():
    async with database.async_session() as db:
        return (await db.execute(select(database.Household.last_seen).where(
            database.Household.device_token == DEV_TOKEN))).scalar()


async def _age(eid, seconds):
    async with database.async_session() as db:
        await db.execute(update(database.Event).where(database.Event.id == eid).values(
            created_at=datetime.now(timezone.utc) - timedelta(seconds=seconds)))
        await db.commit()


def test_button_alert_reaches_police(client, police):
    with _ws(client, police) as ws:
        eid = _button(client)
        msg = ws.receive_json()
    assert (msg["id"], msg["keyword"], msg["clap_count"], msg["category"]) == (eid, "button", 0, "danger")
    assert msg["escalated"] is False
    # the "police" filter covers "danger"
    assert _listed(client, police, eid, "&category=police")["escalated"] is False


def test_device_status_shape_and_auth(client, police):
    eid = _button(client)
    before = client.portal.call(_last_seen)
    assert _status(client, eid).json() == {
        "id": eid, "status": "sent", "category": "danger", "responder_unit": None,
        "accepted_at": None, "escalated": False,
        "answers": {"hurt": None, "situation": None}}
    assert client.portal.call(_last_seen) == before          # polling is not a heartbeat
    assert client.get(f"/api/devices/alerts/{eid}").status_code == 401
    assert _status(client, eid, {"X-Device-Token": "bogus"}).status_code == 401
    assert _status(client, eid, OTHER).status_code == 404
    assert _status(client, 999999).status_code == 404
    assert _status(client, 2**40).status_code == 404

    assert _patch(client, eid, police, "acknowledged").status_code == 200
    body = _status(client, eid).json()
    assert body["status"] == "accepted" and body["responder_unit"] == "Police" and body["accepted_at"]
    assert "responder_police" not in str(body)
    assert _patch(client, eid, police, "resolved").status_code == 200
    assert _status(client, eid).json()["status"] == "resolved"


def test_cancelled_status(client):
    assert _status(client, _button(client, outcome="cancelled")).json()["status"] == "cancelled"


def test_device_status_rate_limit(client, monkeypatch):
    eid = _button(client)
    monkeypatch.setenv("MTEAS_RL_DEVICE_ALERT", "2")
    assert [_status(client, eid).status_code for _ in range(3)] == [200, 200, 429]


def test_device_false_alarm(client, police):
    eid = _button(client)
    assert client.post(f"/api/devices/alerts/{eid}/false-alarm").status_code == 401
    assert _false_alarm(client, eid, OTHER).status_code == 404
    assert _status(client, eid).json()["status"] == "sent"
    before = client.portal.call(_last_seen)
    with _ws(client, police) as ws:
        r = _false_alarm(client, eid)
        msg = ws.receive_json()
    assert r.status_code == 200 and r.json() == {"id": eid, "status": "false_alarm"}
    assert (msg["type"], msg["id"], msg["outcome"]) == ("status_update", eid, "false_alarm")
    assert client.portal.call(_last_seen) == before
    assert _false_alarm(client, eid).status_code == 409
    r = _patch(client, eid, police, "acknowledged")              # the responder lost the race
    assert r.status_code == 409 and "false alarm" in r.json()["detail"]
    assert _patch(client, eid, police, "resolved").status_code == 409


def test_device_false_alarm_after_accept_but_not_after_resolve(client, police):
    eid = _button(client)
    _patch(client, eid, police, "acknowledged")
    assert _false_alarm(client, eid).status_code == 200
    body = _status(client, eid).json()
    assert body["status"] == "false_alarm" and body["accepted_at"]
    done = _button(client)
    _patch(client, done, police, "acknowledged")
    _patch(client, done, police, "resolved")
    assert _false_alarm(client, done).status_code == 409
    assert _false_alarm(client, _button(client, outcome="cancelled")).status_code == 409


def test_concurrent_false_alarms_one_wins(client):
    from concurrent.futures import ThreadPoolExecutor
    eid = _button(client)
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(lambda _: _false_alarm(client, eid).status_code, range(4)))
    assert codes == [200, 409, 409, 409]


def test_responder_false_alarm_rules(client, admin, police, fire):
    eid = _button(client)
    assert _patch(client, eid, fire, "false_alarm").status_code == 403       # wrong category
    with _ws(client, police) as ws:
        assert _patch(client, eid, police, "false_alarm", notes="child pressed it").status_code == 200
        assert ws.receive_json()["outcome"] == "false_alarm"
    row = _listed(client, police, eid)
    assert row["responder_name"] == "responder_police" and row["responded_at"] is None
    assert row["responder_notes"] == "child pressed it"
    assert _status(client, eid).json()["responder_unit"] is None
    assert _patch(client, eid, police, "false_alarm").status_code == 409

    taken = _button(client)
    _patch(client, taken, admin, "acknowledged")
    assert _status(client, taken).json()["responder_unit"] == "Control room"
    assert _patch(client, taken, police, "false_alarm").status_code == 403   # someone else's
    assert _patch(client, taken, admin, "false_alarm").status_code == 200

    done = _button(client)
    _patch(client, done, police, "acknowledged")
    _patch(client, done, police, "resolved")
    assert _patch(client, done, police, "false_alarm").status_code == 409


def test_escalation_computed_and_announced_once(client, admin, police, fire, monkeypatch):
    monkeypatch.setenv("MTEAS_ESCALATE_SECONDS", "3600")
    client.portal.call(escalation.escalate_once)
    eid = _button(client)
    monkeypatch.setenv("MTEAS_ESCALATE_SECONDS", "60")
    assert _status(client, eid).json()["escalated"] is False
    client.portal.call(_age, eid, 120)
    assert _status(client, eid).json()["escalated"] is True
    assert _listed(client, police, eid)["escalated"] is True
    with _ws(client, police) as wp, _ws(client, fire) as wf, _ws(client, admin) as wa:
        assert eid in client.portal.call(escalation.escalate_once)
        for ws in (wp, wf, wa):
            msg = ws.receive_json()
            while msg["id"] != eid:          # older unacknowledged alerts may come first
                msg = ws.receive_json()
            assert msg == {"type": "escalation", "id": eid, "category": "danger", "escalated": True}
    assert client.portal.call(escalation.escalate_once) == []                 # only once
    assert _listed(client, police, eid)["outcome"] == "activated"             # nothing auto-dispatched
    _patch(client, eid, police, "acknowledged")
    assert _status(client, eid).json()["escalated"] is False


def test_background_task_runs_and_cancels(monkeypatch):
    calls = []

    async def fake():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("db hiccup")   # must not kill the loop

    async def scenario():
        task = escalation.start()
        while len(calls) < 2:
            await asyncio.sleep(0.01)
        await escalation.stop(task)
        assert task.cancelled()

    monkeypatch.setattr(escalation, "TICK_SECONDS", 0.01)
    monkeypatch.setattr(escalation, "escalate_once", fake)
    asyncio.run(asyncio.wait_for(scenario(), 5))


def test_escalate_setting_validated(monkeypatch):
    from backend.settings import validate_startup
    monkeypatch.setenv("MTEAS_ESCALATE_SECONDS", "0")
    with pytest.raises(RuntimeError, match="escalate_seconds"):
        validate_startup()


def test_stats_and_analytics_exclude_false_alarms(client, admin, police):
    def read():
        return (client.get("/api/events/stats", headers=admin).json(),
                client.get("/api/admin/analytics/trend", headers=admin).json(),
                client.get("/api/admin/analytics/workload", headers=admin).json())

    s0, t0, w0 = read()
    eid = _button(client)
    _patch(client, eid, police, "acknowledged")
    s1, _, _ = read()
    assert s1["responded"] == s0["responded"] + 1
    assert _false_alarm(client, eid).status_code == 200
    s2, t2, w2 = read()
    assert (s2["pending"], s2["responded"]) == (s0["pending"], s0["responded"])
    assert s2["false_alarm"] == s0["false_alarm"] + 1
    assert s2["avg_response_seconds"] == s0["avg_response_seconds"]
    assert t2["total"] == t0["total"] and t2["false_alarms"] == t0["false_alarms"] + 1
    assert w2 == w0
