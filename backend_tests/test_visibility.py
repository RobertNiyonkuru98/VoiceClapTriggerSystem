"""A responder reads only the alerts their service was alerted to; admin reads all.

Needs TEST_DATABASE_URL (the database is dropped and recreated).
"""
import asyncio
import os
import time

import pytest

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402

from backend import database, escalation, ratelimit  # noqa: E402
from backend.main import app  # noqa: E402
from test_api import DEV_TOKEN, _dispatch, _login, _reset  # noqa: E402

SERVICES = {"police": "police123", "fire": "fire123", "health": "health123"}
# name -> dispatch body, and which services were alerted to it
ALERTS = {
    "police":    ({"category": "police"}, {"police"}),
    "danger":    ({"category": "danger"}, {"police"}),
    "fire":      ({"category": "fire"}, {"fire"}),
    "health":    ({"category": "health"}, {"health"}),
    "unsorted":  ({"category": None}, set(SERVICES)),
    "general":   ({"category": "general"}, set(SERVICES)),
    "added":     ({"category": "danger"}, {"police", "fire"}),   # the answer says "fire"
    "cancelled": ({"category": "police", "outcome": "cancelled"}, set()),   # rang nowhere
}


@pytest.fixture(scope="module")
def client():
    database.engine.sync_engine.dispose(close=False)   # pooled by an earlier module's loop
    asyncio.run(_reset())
    with TestClient(app) as c:
        yield c
    database.engine.sync_engine.dispose(close=False)   # for the next module


@pytest.fixture(scope="module")
def heads(client):
    ratelimit.reset()
    heads = {s: _login(client, f"responder_{s}", pw) for s, pw in SERVICES.items()}
    heads["admin"] = _login(client, "admin", "admin123")
    return heads


@pytest.fixture(scope="module")
def ids(client):
    ratelimit.reset()
    ids = {name: _dispatch(client, **body).json()["id"] for name, (body, _) in ALERTS.items()}
    r = client.post(f"/api/devices/alerts/{ids['added']}/answers", headers={"X-Device-Token": DEV_TOKEN},
                    json={"question": "situation", "answer": "fire"})
    assert r.status_code == 200, r.text
    return ids


def _expected(ids, service):
    return {ids[name] for name, (_, who) in ALERTS.items() if service in who}


def _listed(client, head, query=""):
    r = client.get(f"/api/events?limit=500{query}", headers=head)
    assert r.status_code == 200, r.text
    return {row["id"] for row in r.json()}


@pytest.mark.parametrize("service", SERVICES)
def test_responder_lists_only_their_alerts(client, heads, ids, service):
    assert _listed(client, heads[service]) == _expected(ids, service)


def test_admin_lists_everything(client, heads, ids):
    assert _listed(client, heads["admin"]) == set(ids.values())


def test_filters_cannot_widen_what_a_responder_sees(client, heads, ids):
    fire = heads["fire"]
    assert _listed(client, fire, "&category=health") == set()
    assert _listed(client, fire, "&category=police") == {ids["added"]}
    assert _listed(client, fire, "&outcome=cancelled") == set()
    assert _listed(client, fire, "&outcome=activated,cancelled") == _expected(ids, "fire")


def test_no_other_services_contact_details_in_history(client, heads, ids):
    eid = ids["health"]
    assert client.patch(f"/api/events/{eid}/status", json={"status": "false_alarm"},
                        headers=heads["health"]).status_code == 200
    assert eid in _listed(client, heads["health"], "&outcome=resolved,false_alarm")
    assert _listed(client, heads["police"], "&outcome=resolved,false_alarm") == set()
    assert client.patch(f"/api/events/{eid}/status", json={"status": "acknowledged"},
                        headers=heads["police"]).status_code == 403


@pytest.mark.parametrize("service", SERVICES)
def test_stats_count_only_the_responders_alerts(client, heads, ids, service):
    stats = client.get("/api/events/stats", headers=heads[service]).json()
    assert stats["total"] == len(_expected(ids, service))
    assert stats["cancelled"] == 0
    assert stats["false_alarm"] == (1 if service == "health" else 0)
    assert client.get("/api/events/stats", headers=heads["admin"]).json()["total"] == len(ids)


def test_events_need_a_sign_in(client, ids):
    assert client.get("/api/events").status_code == 401
    assert client.get("/api/events/stats").status_code == 401


def test_escalation_is_only_announced_to_the_alerted_services(client, heads, ids, monkeypatch):
    sent = []

    async def record(message, roles=None):
        sent.append((message["id"], roles))

    monkeypatch.setattr(escalation.manager, "broadcast", record)
    monkeypatch.setenv("MTEAS_ESCALATE_SECONDS", "1")
    time.sleep(1.2)
    escalation._announced.clear()
    client.portal.call(escalation.escalate_once)
    roles = dict(sent)
    assert roles[ids["fire"]] == ["fire_responder"]
    assert roles[ids["added"]] == ["police_responder", "fire_responder"]
    assert roles[ids["unsorted"]] is None


def test_the_device_code_never_reaches_a_responder_or_the_log(client, heads, ids):
    """The code is the home's password: with it anyone can send alerts as that home."""
    for who in ("police", "admin"):
        listed = client.get("/api/events", headers=heads[who])
        assert listed.status_code == 200
        assert DEV_TOKEN not in listed.text
    assert _dispatch(client, device_id="dev_not_a_home").status_code == 401
    logs = client.get("/api/admin/logs", headers=heads["admin"])
    assert logs.status_code == 200, logs.text
    assert DEV_TOKEN not in logs.text and "dev_not_a_home" not in logs.text
