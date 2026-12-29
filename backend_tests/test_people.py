"""People around the home: trusted people, community first responders and their links.

Needs TEST_DATABASE_URL (the database is dropped and recreated).
"""
import asyncio
import os
import re
from datetime import datetime, timedelta, timezone

import pytest

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Select, select, update  # noqa: E402

from test_api import DEV_TOKEN, _dispatch, _login, _reset  # noqa: E402  (sets DATABASE_URL first)

from backend import database, ratelimit, sms  # noqa: E402
from backend.main import app  # noqa: E402

HOME = {"X-Device-Token": DEV_TOKEN}
OTHER = {"X-Device-Token": "dev_other_home"}
ADDRESS = "KN 3 Ave, Kigali, Rwanda"


@pytest.fixture(scope="module")
def client():
    database.engine.sync_engine.dispose(close=False)   # pooled by an earlier module's loop
    asyncio.run(_reset())
    with TestClient(app) as c:
        yield c
    database.engine.sync_engine.dispose(close=False)   # for the next module


def _sql(client, statement):
    async def go():
        async with database.async_session() as db:
            result = await db.execute(statement)
            rows = result.all() if isinstance(statement, Select) else None
            await db.commit()
            return rows
    return client.portal.call(go)


@pytest.fixture(autouse=True)
def clean(client, monkeypatch):
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.delenv("MTEAS_SMS_OUTBOX", raising=False)
    ratelimit.reset()
    sms.set_provider(sms.FakeSmsProvider())
    for model in (database.AlertLink, database.TrustedPerson, database.CommunityResponder, database.Event):
        _sql(client, model.__table__.delete())
    _sql(client, database.Household.__table__.delete().where(database.Household.device_token == "dev_other_home"))
    _sql(client, database.Household.__table__.insert().values(
        owner_name="Other Home", address="Elsewhere", lat=0, lng=0, phone="1", device_token="dev_other_home",
        created_at=datetime.now(timezone.utc)))
    _sql(client, update(database.Household).values(sector=None, share_address_with_volunteers=False))


@pytest.fixture
def admin(client):
    return _login(client, "admin", "admin123")


def _add(client, head=HOME, **kw):
    body = {"name": "Grace", "phone": "+250 788 111 222", "relation": "neighbour", **kw}
    return client.post("/api/devices/people", headers=head, json=body)


def _tokens():
    return [re.search(r"/a#(\S+)", m["text"]).group(1) for m in sms.get_provider().outbox]


def _view(client, token):
    return client.post("/api/link/view", json={"token": token})


def _answer(client, token, response="going"):
    return client.post("/api/link/respond", json={"token": token, "response": response})


def _volunteer(client, admin, sector="Gasabo, Remera", phone="0788 333 444", approve=True):
    r = client.post("/api/community/signup", json={"name": "Jean", "phone": phone, "sector": sector})
    assert r.json() == {"status": "pending"}
    vid = client.get("/api/admin/community", headers=admin).json()[-1]["id"]
    if approve:
        client.patch(f"/api/admin/community/{vid}", headers=admin, json={"status": "approved"})
    return vid


# ── choosing people ────────────────────────────────────────────────────────

def test_only_the_household_chooses_at_most_five(client, admin):
    assert client.get("/api/devices/people").status_code == 401
    assert _add(client, head={"X-Device-Token": "nope"}).status_code == 401
    assert _add(client, head=admin).status_code == 401           # not even an administrator
    for i in range(5):
        assert _add(client, name=f"P{i}").status_code == 201
    assert _add(client, name="sixth").status_code == 409
    people = client.get("/api/devices/people", headers=HOME).json()["people"]
    assert len(people) == 5 and people[0]["share_address"] is False
    assert people[0]["phone"] == "+250788111222"


@pytest.mark.parametrize("bad", [{"phone": "112"}, {"phone": "call me"}, {"name": "  "},
                                 {"name": "x" * 61}, {"relation": ""}])
def test_bad_details_are_refused(client, bad):
    assert _add(client, **bad).status_code == 422


def test_one_household_cannot_read_or_remove_anothers_people(client):
    mine = _add(client).json()["people"][0]["id"]
    assert client.get("/api/devices/people", headers=OTHER).json()["people"] == []
    assert client.delete(f"/api/devices/people/{mine}", headers=OTHER).status_code == 404
    assert client.delete(f"/api/devices/people/{mine}", headers=HOME).json()["people"] == []


# ── the alert ──────────────────────────────────────────────────────────────

def test_every_alert_messages_each_person_once(client):
    _add(client)
    _add(client, name="Eric", phone="0788999000")
    body = {"category": "fire", "client_event_id": "one"}
    eid = _dispatch(client, **body).json()["id"]
    assert _dispatch(client, **body).json()["status"] == "duplicate"
    _dispatch(client, outcome="cancelled")
    box = sms.get_provider().outbox
    assert [m["to"] for m in box] == ["+250788111222", "0788999000"]
    assert all(ADDRESS not in m["text"] and "not an official" in m["text"] for m in box)
    assert len(set(_tokens())) == 2 and all(len(t) >= 43 for t in _tokens())
    stored = {h for (h,) in _sql(client, select(database.AlertLink.token_hash))}
    assert not stored & set(_tokens())                      # only hashes are kept
    status = client.get(f"/api/devices/alerts/{eid}", headers=HOME).json()
    assert status["people"] == {"told": 2, "simulated": True, "going": []}


def test_a_failing_number_does_not_stop_the_others(client):
    class Flaky(sms.FakeSmsProvider):
        async def send(self, to, text):
            if to.endswith("222"):
                raise RuntimeError("refused")
            await super().send(to, text)
    sms.set_provider(Flaky())
    _add(client)
    _add(client, name="Eric", phone="0788999000")
    eid = _dispatch(client).json()["id"]
    assert client.get(f"/api/devices/alerts/{eid}", headers=HOME).json()["people"]["told"] == 1


def test_going_and_cant_reach_the_home_and_the_responder(client):
    _add(client)
    eid = _dispatch(client, category="police").json()["id"]
    token = _tokens()[0]
    police = _login(client, "responder_police", "police123")
    with client.websocket_connect("/ws/responder") as ws:
        ws.send_json({"type": "auth", "token": police["Authorization"].split()[1]})
        assert ws.receive_json()["type"] == "auth_ok"
        assert _answer(client, token).json()["response"] == "going"
        assert ws.receive_json()["helpers"][0]["response"] == "going"
        assert _answer(client, token).status_code == 200      # again: nothing changes
        going = client.get(f"/api/devices/alerts/{eid}", headers=HOME).json()
        assert [g["name"] for g in going["people"]["going"]] == ["Grace"]
        assert going["status"] == "sent"                      # never counted as a responder
        row = client.get("/api/events", headers=police).json()[0]
        assert row["outcome"] == "activated" and "phone" not in row["helpers"][0]
        assert _answer(client, token, "cant").json()["response"] == "cant"
        assert ws.receive_json()["helpers"][0]["response"] == "cant"
    assert client.get(f"/api/devices/alerts/{eid}", headers=HOME).json()["people"]["going"] == []
    assert _answer(client, token, "maybe").status_code == 422


@pytest.mark.parametrize("close", ["false_alarm", "resolved"])
def test_closing_updates_the_page_and_stops_the_buttons(client, admin, close):
    _add(client, share_address=True)
    eid = _dispatch(client).json()["id"]
    token = _tokens()[0]
    assert _view(client, token).json()["address"] == ADDRESS
    if close == "resolved":
        client.patch(f"/api/events/{eid}/status", headers=admin, json={"status": "acknowledged"})
        assert _view(client, token).json()["status"] == "accepted"
    client.patch(f"/api/events/{eid}/status", headers=admin, json={"status": close})
    page = _view(client, token).json()
    assert page["status"] == ("closed" if close == "resolved" else "false_alarm")
    assert page["address"] is None and page["who"] is None
    assert _answer(client, token).status_code == 409


# ── the link ───────────────────────────────────────────────────────────────

def test_address_only_if_the_household_allowed_it_for_that_person(client):
    _add(client)
    _add(client, name="Eric", phone="0788999000", share_address=True)
    _dispatch(client)
    hidden, shown = (_view(client, t) for t in _tokens())
    assert hidden.json()["address"] is None and ADDRESS not in hidden.text
    assert shown.json()["address"] == ADDRESS
    assert shown.json()["who"] == "Test Home (Rwanda)"
    assert shown.headers["cache-control"] == "no-store"
    assert set(shown.json()) == {"status", "you", "kind", "who", "address", "raised_at",
                                 "expires_at", "response"}


def test_guessed_altered_expired_and_removed_links_look_the_same(client):
    pid = _add(client).json()["people"][0]["id"]
    _dispatch(client)
    token = _tokens()[0]
    flipped = token[:-1] + ("A" if token[-1] != "A" else "B")
    answers = [_view(client, t) for t in ("", "1", flipped, "x" * 43)]
    stored = _sql(client, select(database.AlertLink.token_hash))[0][0]
    answers.append(_view(client, stored))                     # a leaked hash is not a key
    _sql(client, update(database.AlertLink).values(
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
    answers += [_view(client, token), _answer(client, token)]
    _sql(client, update(database.AlertLink).values(
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5)))
    assert _view(client, token).status_code == 200
    client.delete(f"/api/devices/people/{pid}", headers=HOME)
    answers += [_view(client, token), _answer(client, token)]
    assert {(r.status_code, r.json()["detail"]) for r in answers} == {
        (404, "This link is not valid or has expired")}


def test_links_last_as_long_as_configured(client, monkeypatch):
    monkeypatch.setenv("MTEAS_LINK_MINUTES", "7")
    _add(client)
    _dispatch(client)
    left = datetime.fromisoformat(_view(client, _tokens()[0]).json()["expires_at"]) - datetime.now(timezone.utc)
    assert timedelta(minutes=6) < left <= timedelta(minutes=7)


def test_a_link_opens_its_own_alert_only(client):
    _add(client)
    first = _dispatch(client).json()["id"]
    second = _dispatch(client).json()["id"]
    a, b = _tokens()
    _answer(client, a)
    going = lambda eid: client.get(f"/api/devices/alerts/{eid}", headers=HOME).json()["people"]["going"]  # noqa: E731
    assert going(first) and not going(second)
    assert _view(client, b).json()["response"] is None
    for path in ("/api/events", "/api/devices/people", f"/api/devices/alerts/{first}"):
        assert client.get(path, headers={"Authorization": f"Bearer {a}", "X-Device-Token": a}).status_code == 401


@pytest.mark.parametrize("path,env", [("view", "MTEAS_RL_LINK"), ("respond", "MTEAS_RL_LINK_RESPOND")])
def test_link_requests_are_rate_limited(client, monkeypatch, path, env):
    monkeypatch.setenv(env, "3")
    body = {"token": "guess", "response": "going"}
    codes = [client.post(f"/api/link/{path}", json=body).status_code for _ in range(4)]
    assert codes == [404, 404, 404, 429]


def test_people_and_signup_are_rate_limited(client, monkeypatch):
    monkeypatch.setenv("MTEAS_RL_PEOPLE", "2")
    monkeypatch.setenv("MTEAS_RL_SIGNUP", "2")
    assert [client.get("/api/devices/people", headers=HOME).status_code for _ in range(3)] == [200, 200, 429]
    body = {"name": "J", "phone": "0788333444", "sector": "Gasabo, Remera"}
    assert [client.post("/api/community/signup", json=body).status_code for _ in range(3)] == [200, 200, 429]


# ── community first responders ─────────────────────────────────────────────

def _home_sector(client, sector="gasabo / REMERA", share=None):
    body = {"sector": sector}
    if share is not None:
        body["share_address_with_volunteers"] = share
    assert client.patch("/api/devices/people/settings", headers=HOME, json=body).status_code == 200


def test_only_approved_volunteers_of_the_sector_hear_of_health_alerts(client, admin):
    _home_sector(client)
    _volunteer(client, admin, approve=False, phone="0788000001")
    _volunteer(client, admin, sector="Kicukiro, Gatenga", phone="0788000002")
    _volunteer(client, admin, phone="0788000003")
    _dispatch(client, category="fire")
    assert not sms.get_provider().outbox
    _dispatch(client, category="health")
    assert [m["to"] for m in sms.get_provider().outbox] == ["0788000003"]
    page = _view(client, _tokens()[0]).json()
    assert page["kind"] == "volunteer" and page["address"] is None
    _home_sector(client, share=True)
    assert _view(client, _tokens()[0]).json()["address"] == ADDRESS


def test_a_medical_answer_brings_in_volunteers(client, admin):
    _home_sector(client)
    _volunteer(client, admin)
    eid = _dispatch(client, category="police").json()["id"]
    assert not sms.get_provider().outbox
    client.post(f"/api/devices/alerts/{eid}/answers", headers=HOME,
                json={"question": "situation", "answer": "medical"})
    assert len(sms.get_provider().outbox) == 1


def test_suspending_stops_links_and_new_messages(client, admin):
    _home_sector(client)
    vid = _volunteer(client, admin)
    _dispatch(client, category="health")
    token = _tokens()[0]
    client.patch(f"/api/admin/community/{vid}", headers=admin, json={"status": "suspended"})
    assert _view(client, token).status_code == 404
    assert _answer(client, token).status_code == 404
    _dispatch(client, category="health")
    assert len(sms.get_provider().outbox) == 1
    # asking again does not undo the suspension, and looks like a first request
    again = client.post("/api/community/signup", json={"name": "Jean", "phone": "0788333444", "sector": "x"})
    assert again.json() == {"status": "pending"}
    assert [v["status"] for v in client.get("/api/admin/community", headers=admin).json()] == ["suspended"]


def test_only_an_admin_manages_volunteers_and_reads_the_outbox(client, admin):
    fire = _login(client, "responder_fire", "fire123")
    for head in ({}, fire, HOME):
        assert client.get("/api/admin/community", headers=head).status_code in (401, 403)
        assert client.get("/api/admin/sms-outbox", headers=head).status_code in (401, 403)
        assert client.patch("/api/admin/community/1", headers=head,
                            json={"status": "approved"}).status_code in (401, 403)
    assert client.get("/api/admin/sms-outbox", headers=admin).json()["simulated"] is True


def test_the_outbox_is_off_in_production_unless_asked_for(client, admin, monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("MTEAS_JWT_SECRET", os.environ.get("MTEAS_JWT_SECRET", "test-secret"))
    assert client.get("/api/admin/sms-outbox", headers=admin).status_code == 404
    monkeypatch.setenv("MTEAS_SMS_OUTBOX", "1")
    assert client.get("/api/admin/sms-outbox", headers=admin).status_code == 200


def test_deleting_the_household_ends_its_links(client, admin):
    hid = _sql(client, select(database.Household.id).where(database.Household.device_token == "dev_other_home"))[0][0]
    _add(client, head=OTHER)
    _dispatch(client, device_id="dev_other_home")
    token = _tokens()[0]
    assert client.delete(f"/api/admin/households/{hid}", headers=admin).status_code == 200
    assert _view(client, token).status_code == 404
