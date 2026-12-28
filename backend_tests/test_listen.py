"""Live listening: who may receive a home's audio, and when it stops.

Needs TEST_DATABASE_URL (the database is dropped and recreated).
"""
import asyncio
import json
import os
import time

import pytest

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from test_api import DEV_TOKEN, _login, _reset  # noqa: E402  (first: sets DATABASE_URL)
from backend import database, ratelimit, syslog  # noqa: E402
from backend.main import app  # noqa: E402
from backend.routes import listen  # noqa: E402
from test_safety_loop import MINE, OTHER_TOKEN, _add_other_household, _button  # noqa: E402

ORIGIN = {"origin": "http://localhost:5173"}
FRAME = bytes(range(256)) * 12 + bytes(128)          # 3200 bytes = 100 ms
ALLOW = {**MINE, "X-Listen-Allowed": "1"}


@pytest.fixture(scope="module")
def client():
    database.engine.sync_engine.dispose(close=False)
    asyncio.run(_reset())
    with TestClient(app) as c:
        c.portal.call(_add_other_household)
        yield c


@pytest.fixture(scope="module")
def who(client):
    admin = _login(client, "admin", "admin123")
    r = client.post("/api/admin/users", headers=admin, json={
        "username": "police_two", "password": "police-two-1", "role": "police_responder"})
    assert r.status_code == 201, r.text
    users = {"police": ("responder_police", "police123"), "police2": ("police_two", "police-two-1"),
             "fire": ("responder_fire", "fire123"), "health": ("responder_health", "health123")}
    return {"admin": admin, **{k: _login(client, *v) for k, v in users.items()}}


@pytest.fixture(autouse=True)
def _clean(client):
    ratelimit.reset()
    client.portal.call(_reset_relay)
    yield
    client.portal.call(_reset_relay)
    while _open:                                  # or the client can not shut down
        try:
            _open.pop().__exit__(None, None, None)
        except Exception:
            pass


async def _reset_relay():
    listen.reset()


def _token(headers):
    return headers["Authorization"].split()[1]


def _patch(client, eid, headers, status):
    r = client.patch(f"/api/events/{eid}/status", headers=headers, json={"status": status})
    assert r.status_code == 200, r.text


def _incident(client, who, by="police", allow=True):
    """A police alert accepted by `by`, with the home saying it allows listening."""
    eid = _button(client)
    if by:
        _patch(client, eid, who[by], "acknowledged")
    r = client.get(f"/api/devices/alerts/{eid}", headers=ALLOW if allow else MINE)
    assert "listen" not in r.json()                  # nobody pressed Listen
    return eid


def _available(client, headers, eid):
    return client.get(f"/api/events/{eid}/listen", headers=headers).json()["available"]


_open = []


def _responder(client, eid, headers, origin=ORIGIN):
    ws = client.websocket_connect("/ws/listen/responder", headers=origin)
    ws.__enter__()
    _open.append(ws)
    ws.send_json({"type": "auth", "token": _token(headers), "event_id": eid})
    return ws


def _device(client, eid, token=DEV_TOKEN, headers=None):
    ws = client.websocket_connect("/ws/listen/device", headers=headers or {})
    ws.__enter__()
    _open.append(ws)
    ws.send_json({"type": "auth", "token": token, "event_id": eid})
    return ws


def _json(ws, skip=("ok",)):
    while True:
        msg = json.loads(ws.receive_text())
        if msg["type"] not in skip:
            return msg


def _end_reason(ws):
    """Read until the end message; audio after the stop would show up here."""
    for _ in range(40):
        msg = ws.receive()
        if msg.get("type") == "websocket.close":
            return None
        if msg.get("text"):
            data = json.loads(msg["text"])
            if data["type"] == "end":
                return data["reason"]
    raise AssertionError("no end message")


def _live(client, who, eid=None, by="police"):
    """A running session: (event id, responder socket, device socket)."""
    eid = eid or _incident(client, who, by)
    r = _responder(client, eid, who[by])
    assert _json(r)["type"] == "waiting"
    asked = client.get(f"/api/devices/alerts/{eid}", headers=ALLOW).json()
    assert asked["listen"] is True
    d = _device(client, eid)
    assert _json(d)["type"] == "go"
    assert _json(r)["type"] == "started"
    d.send_bytes(FRAME)
    assert r.receive_bytes() == FRAME
    return eid, r, d


def _refused(client, eid, headers):
    ws = _responder(client, eid, headers)
    assert _end_reason(ws) == "not_allowed"
    assert not listen._sessions


# ── who may listen ─────────────────────────────────────────────────────────

def test_nobody_before_acceptance(client, who):
    eid = _incident(client, who, by=None)
    for name in ("admin", "police", "police2", "fire", "health"):
        assert _available(client, who[name], eid) is False
        _refused(client, eid, who[name])


def test_only_the_accepting_responder(client, who):
    eid = _incident(client, who)
    assert _available(client, who["police"], eid) is True
    for name in ("police2", "fire", "health", "admin"):
        assert _available(client, who[name], eid) is False, name
        _refused(client, eid, who[name])
    assert client.get(f"/api/events/{eid}/listen").status_code == 401


def test_an_admin_who_accepted_still_can_not_listen(client, who):
    eid = _incident(client, who, by="admin")
    assert _available(client, who["admin"], eid) is False
    _refused(client, eid, who["admin"])


def test_added_service_may_listen_once_it_accepts(client, who):
    eid = _incident(client, who, by=None)
    r = client.post(f"/api/devices/alerts/{eid}/answers", headers=MINE,
                    json={"question": "situation", "answer": "fire"})
    assert r.status_code == 200
    _refused(client, eid, who["fire"])
    _patch(client, eid, who["fire"], "acknowledged")
    client.get(f"/api/devices/alerts/{eid}", headers=ALLOW)
    assert _available(client, who["fire"], eid) is True
    assert _available(client, who["police"], eid) is False      # has not accepted
    _live(client, who, eid, by="fire")


def test_one_listener_at_a_time(client, who):
    eid = _incident(client, who, by=None)
    client.post(f"/api/devices/alerts/{eid}/answers", headers=MINE,
                json={"question": "situation", "answer": "fire"})
    _patch(client, eid, who["police"], "acknowledged")
    _patch(client, eid, who["fire"], "acknowledged")
    client.get(f"/api/devices/alerts/{eid}", headers=ALLOW)
    _, r, d = _live(client, who, eid)
    second = _responder(client, eid, who["fire"])
    assert _end_reason(second) == "busy"
    d.send_bytes(FRAME)
    assert r.receive_bytes() == FRAME


def test_home_that_does_not_allow_it_is_never_asked(client, who):
    """An old device, or the setting off: no header, so no offer and no request."""
    eid = _incident(client, who, allow=False)
    assert _available(client, who["police"], eid) is False
    ws = _responder(client, eid, who["police"])
    assert _end_reason(ws) == "not_available"
    assert "listen" not in client.get(f"/api/devices/alerts/{eid}", headers=MINE).json()


def test_setting_turned_off_withdraws_the_offer(client, who):
    eid = _incident(client, who)
    client.get(f"/api/devices/alerts/{eid}", headers=MINE)
    assert _available(client, who["police"], eid) is False


# ── origin and device authentication ───────────────────────────────────────

def test_origin_checks(client, who):
    eid = _incident(client, who)
    for origin in ({}, {"origin": "https://evil.example"}):
        with pytest.raises(WebSocketDisconnect):
            _responder(client, eid, who["police"], origin=origin)
    with pytest.raises(WebSocketDisconnect):        # a browser can not pose as the home
        _device(client, eid, headers=ORIGIN)


def test_device_must_be_this_household_and_wanted(client, who):
    eid = _incident(client, who)
    assert _end_reason(_device(client, eid)) == "not_wanted"            # nobody asked
    r = _responder(client, eid, who["police"])
    assert _json(r)["type"] == "waiting"
    for token in (OTHER_TOKEN, "nope"):
        assert _end_reason(_device(client, eid, token=token)) == "not_wanted"
    assert _end_reason(_device(client, eid + 999)) == "not_wanted"
    d = _device(client, eid)
    assert _json(d)["type"] == "go"
    assert _end_reason(_device(client, eid)) == "not_wanted"            # a second microphone


def test_nothing_goes_from_responder_to_home(client, who):
    _, r, d = _live(client, who)
    r.send_text(json.dumps({"type": "say", "text": "hello"}))
    r.send_bytes(FRAME)                                  # not allowed: ends the session
    for _ in range(20):
        msg = d.receive()
        assert msg.get("bytes") is None
        if msg.get("text"):
            data = json.loads(msg["text"])
            assert data["type"] in ("ok", "end") and "text" not in data
            if data["type"] == "end":
                return
    raise AssertionError("the session did not end")


# ── when it stops ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("status", ["resolved", "false_alarm"])
def test_closing_the_incident_stops_at_once(client, who, status):
    eid, r, d = _live(client, who)
    _patch(client, eid, who["police"], status)
    assert not listen._sessions
    assert _end_reason(r) == "closed"
    assert _end_reason(d) == "closed"
    assert _available(client, who["police"], eid) is False


def test_residents_false_alarm_stops(client, who):
    eid, r, d = _live(client, who)
    assert client.post(f"/api/devices/alerts/{eid}/false-alarm", headers=MINE).status_code == 200
    assert _end_reason(r) == "closed"
    assert _end_reason(d) == "closed"


@pytest.mark.parametrize("why,reason", [("household", "household_stopped"), ("quiet", "quiet"),
                                        ("setting_off", "setting_off")])
def test_the_home_stops_it(client, who, why, reason):
    eid, r, d = _live(client, who)
    d.send_json({"type": "stop", "reason": why})
    assert _end_reason(r) == reason
    assert _available(client, who["police"], eid) is False       # until the home says so again
    client.get(f"/api/devices/alerts/{eid}", headers=ALLOW)
    assert _available(client, who["police"], eid) is (why != "household")


def test_closing_either_side_stops_the_other(client, who):
    _, r, d = _live(client, who)
    r.close()
    assert _end_reason(d) == "responder_left"
    _, r, d = _live(client, who)
    d.close()
    assert _end_reason(r) == "home_stopped"


def test_silent_responder_is_dropped(client, who, monkeypatch):
    monkeypatch.setattr(listen, "RESPONDER_SILENT", 0.5)
    monkeypatch.setattr(listen, "RECHECK", 0.1)
    _, r, d = _live(client, who)
    assert _end_reason(r) == "responder_left"
    assert _end_reason(d) == "responder_left"


def test_hard_time_limit_counts_all_sessions(client, who, monkeypatch):
    monkeypatch.setattr(listen, "MAX_SECONDS", 1.0)
    monkeypatch.setattr(listen, "RECHECK", 0.1)
    eid, r, d = _live(client, who)
    assert _end_reason(r) == "time_limit"
    assert _end_reason(d) == "time_limit"
    client.get(f"/api/devices/alerts/{eid}", headers=ALLOW)
    assert _available(client, who["police"], eid) is False


def test_deactivated_account_is_cut_off(client, who, monkeypatch):
    monkeypatch.setattr(listen, "RECHECK", 0.1)
    _, r, d = _live(client, who)
    users = client.get("/api/admin/users", headers=who["admin"]).json()
    uid = next(u["id"] for u in users if u["username"] == "responder_police")
    try:
        client.patch(f"/api/admin/users/{uid}", headers=who["admin"])
        assert _end_reason(r) == "closed"
    finally:
        client.patch(f"/api/admin/users/{uid}", headers=who["admin"])


def test_no_device_answer(client, who, monkeypatch):
    monkeypatch.setattr(listen, "JOIN_TIMEOUT", 0.2)
    monkeypatch.setattr(listen, "RECHECK", 0.1)
    eid = _incident(client, who)
    r = _responder(client, eid, who["police"])
    assert _json(r)["type"] == "waiting"
    assert _end_reason(r) == "no_answer"


# ── limits, logs, storage ──────────────────────────────────────────────────

def test_oversized_and_malformed_frames_end_it(client, who):
    for bad in (bytes(listen.MAX_FRAME + 2), b"\x00\x01\x02"):
        _, r, d = _live(client, who)
        d.send_bytes(bad)
        assert _end_reason(r) == "bad_frame"


def test_rate_limit_drops_and_queue_is_bounded(client):
    async def run():
        s = listen.Session(1, 1, "x")
        for i in range(100):
            s.push(bytes([i]) * 3200)
        return len(s.audio), s.audio[0][0], s.tokens
    queued, oldest, tokens = client.portal.call(run)
    assert queued == listen.QUEUE_FRAMES
    assert oldest >= 1 and tokens < 3200           # one second's burst, then dropped


def test_too_many_connections(client, who, monkeypatch):
    monkeypatch.setenv("MTEAS_RL_LISTEN", "1")
    ratelimit.reset()
    eid = _incident(client, who)
    _responder(client, eid, who["police"])
    with pytest.raises(WebSocketDisconnect):
        _responder(client, eid, who["police"])


def test_logs_only_start_and_stop_and_no_audio_is_kept(client, who):
    before = len(syslog._memory)
    eid, r, d = _live(client, who)
    d.send_bytes(FRAME)
    r.receive_bytes()
    _patch(client, eid, who["police"], "resolved")
    _end_reason(r)
    lines = [e["message"] for e in syslog._memory[before:] if e["source"] == "listen"]
    assert lines == [f"Event #{eid}: live listening by responder_police started",
                     f"Event #{eid}: live listening by responder_police stopped (closed)"]

    async def columns():
        async with database.async_session() as db:
            rows = (await db.execute(select(database.Event))).scalars().all()
            logs = (await db.execute(select(database.SystemLog.message))).scalars().all()
            return [str(vars(e)) for e in rows] + list(logs)
    time.sleep(0.3)
    stored = " ".join(client.portal.call(columns))
    assert "\\x00\\x01\\x02" not in stored and "\x00\x01\x02" not in stored
    assert set(database.Base.metadata.tables) == {"users", "households", "events", "system_logs",
                                                  "trusted_people", "community_responders", "alert_links"}
