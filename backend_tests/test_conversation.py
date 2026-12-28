"""The resident's answers: own household only, idempotent, live, and an added service.

Needs TEST_DATABASE_URL (the database is dropped and recreated).
"""
import asyncio
import os

import pytest

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402

from backend import database, ratelimit  # noqa: E402
from backend.main import app  # noqa: E402
from test_api import _login, _reset  # noqa: E402
from test_safety_loop import MINE, OTHER, _add_other_household, _button, _status, _ws  # noqa: E402


@pytest.fixture(scope="module")
def client():
    database.engine.sync_engine.dispose(close=False)   # pooled by an earlier module's loop
    asyncio.run(_reset())
    with TestClient(app) as c:
        c.portal.call(_add_other_household)
        yield c


@pytest.fixture(scope="module")
def who(client):
    users = {"admin": ("admin", "admin123"), "police": ("responder_police", "police123"),
             "fire": ("responder_fire", "fire123"), "health": ("responder_health", "health123")}
    return {k: _login(client, *v) for k, v in users.items()}


@pytest.fixture(autouse=True)
def _no_limits():
    ratelimit.reset()


def _answer(client, eid, question, answer, headers=MINE):
    return client.post(f"/api/devices/alerts/{eid}/answers", headers=headers,
                       json={"question": question, "answer": answer})


def _patch(client, eid, headers, status):
    return client.patch(f"/api/events/{eid}/status", headers=headers, json={"status": status})


def _event(client, headers, eid, query=""):
    return next(e for e in client.get(f"/api/events?limit=500{query}", headers=headers).json()
                if e["id"] == eid)


def test_own_household_only_and_valid_answers(client):
    eid = _button(client)
    assert _answer(client, eid, "hurt", "yes", OTHER).status_code == 404
    assert _answer(client, eid, "hurt", "yes", {"X-Device-Token": "nope"}).status_code == 401
    assert _answer(client, eid, "hurt", "fire").status_code == 422
    assert _answer(client, eid, "mood", "yes").status_code == 422
    assert _status(client, eid).json()["answers"] == {"hurt": None, "situation": None}


def test_idempotent_and_never_taken_back(client, who):
    eid = _button(client)
    assert _answer(client, eid, "hurt", "no_answer").json()["stored"] is True
    assert _answer(client, eid, "hurt", "yes").json()["stored"] is True      # a late real answer
    for again in ("yes", "no", "no_answer"):
        r = _answer(client, eid, "hurt", again)
        assert r.status_code == 200 and r.json()["stored"] is False
        assert r.json()["answers"]["hurt"] == "yes"
    assert _event(client, who["police"], eid)["answer_hurt"] == "yes"
    assert _event(client, who["police"], eid)["category"] == "danger"


def test_fire_answer_alerts_fire_and_police_keeps_it(client, who):
    with _ws(client, who["police"]) as police, _ws(client, who["fire"]) as fire:
        eid = _button(client)
        assert police.receive_json()["type"] == "emergency_alert"
        assert _answer(client, eid, "situation", "fire").status_code == 200
        alert = fire.receive_json()
        assert (alert["type"], alert["id"], alert["also_category"]) == ("emergency_alert", eid, "fire")
        assert alert["location"]["owner_name"] and "dispatch_text" not in alert
        assert fire.receive_json()["type"] == "answers"
        update = police.receive_json()
        assert update["type"] == "answers" and update["answer_situation"] == "fire"

    assert _event(client, who["fire"], eid, "&category=fire")["category"] == "danger"
    assert _event(client, who["police"], eid, "&category=police")

    # fire accepts for itself: police still has to, and fire cannot close it
    assert _patch(client, eid, who["health"], "acknowledged").status_code == 403
    assert _patch(client, eid, who["fire"], "acknowledged").status_code == 200
    assert _patch(client, eid, who["fire"], "acknowledged").status_code == 409
    assert _patch(client, eid, who["fire"], "resolved").status_code == 403
    assert _patch(client, eid, who["fire"], "false_alarm").status_code == 403
    assert _event(client, who["police"], eid)["outcome"] == "activated"
    device = _status(client, eid).json()
    assert (device["status"], device["responder_unit"]) == ("accepted", "Fire")

    assert _patch(client, eid, who["police"], "acknowledged").status_code == 200
    assert _status(client, eid).json()["responder_unit"] == "Police"
    assert _patch(client, eid, who["police"], "resolved").status_code == 200
    assert _answer(client, eid, "hurt", "yes").status_code == 409


def test_medical_answer_after_acceptance_still_reaches_health(client, who):
    eid = _button(client)
    assert _patch(client, eid, who["police"], "acknowledged").status_code == 200
    with _ws(client, who["health"]) as health:
        assert _answer(client, eid, "situation", "medical").status_code == 200
        assert health.receive_json()["also_category"] == "health"
    assert _patch(client, eid, who["health"], "acknowledged").status_code == 200
    e = _event(client, who["police"], eid)
    assert (e["responder_name"], e["also_responder_name"]) == ("responder_police", "responder_health")


def test_same_service_or_danger_adds_nobody(client, who):
    for category, answer in (("fire", "fire"), ("danger", "danger"), ("health", "medical")):
        eid = _button(client, category=category, keyword="help")
        _answer(client, eid, "situation", answer)
        assert _event(client, who["admin"], eid)["also_category"] is None


def test_unsorted_alert_can_be_accepted_by_any_service(client, who):
    for service in ("police", "fire", "health"):
        eid = _button(client, category=None, keyword="help")
        assert _patch(client, eid, who[service], "acknowledged").status_code == 200


def test_general_alert_stays_open_to_the_named_service(client, who):
    eid = _button(client, category=None, keyword="help")
    _answer(client, eid, "situation", "fire")
    assert _patch(client, eid, who["fire"], "acknowledged").status_code == 200
    assert _event(client, who["fire"], eid)["outcome"] == "acknowledged"
    assert _patch(client, eid, who["fire"], "resolved").status_code == 200


def test_rate_limited(client, monkeypatch):
    eid = _button(client)
    monkeypatch.setenv("MTEAS_RL_ANSWERS", "2")
    codes = [_answer(client, eid, "hurt", "yes").status_code for _ in range(3)]
    assert codes == [200, 200, 429]
