"""Backend API tests (pytest). Needs a throwaway Postgres: set TEST_DATABASE_URL.

    TEST_DATABASE_URL=postgresql+asyncpg://user@localhost/mteas_test pytest backend_tests

WARNING: the target database is dropped and recreated on every run.
"""
import asyncio
import os

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
if not TEST_DB:
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

os.environ["DATABASE_URL"] = TEST_DB
os.environ["MTEAS_JWT_SECRET"] = "test-secret"
os.environ.pop("ENV", None)
os.environ.pop("MTEAS_ALLOW_UNREGISTERED_DEVICES", None)

from fastapi.testclient import TestClient  # noqa: E402

from backend import database  # noqa: E402
from backend import ratelimit  # noqa: E402
from backend.main import app  # noqa: E402

DEV_TOKEN = "dev_kigali_123"   # seeded household


async def _reset():
    async with database.engine.begin() as conn:
        await conn.run_sync(database.Base.metadata.drop_all)
        await conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    await database.engine.dispose()


@pytest.fixture(scope="module")
def client():
    asyncio.run(_reset())
    with TestClient(app) as c:
        yield c


def _login(client, user, pw):
    r = client.post("/api/auth/login", data={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def admin(client):
    return _login(client, "admin", "admin123")


@pytest.fixture(scope="module")
def fire(client):
    return _login(client, "responder_fire", "fire123")


@pytest.fixture(scope="module")
def police(client):
    return _login(client, "responder_police", "police123")


def _dispatch(client, **over):
    body = {"keyword": "jesus", "clap_count": 2, "category": "fire",
            "outcome": "activated", "device_id": DEV_TOKEN}
    body.update(over)
    return client.post("/api/dispatch", json=body)


def test_health(client):
    assert client.get("/").json()["status"] == "running"


def test_health_reports_deployed_commit(client, monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abc123")
    assert client.get("/").json()["commit"] == "abc123"


def test_login_rejects_bad_password(client):
    r = client.post("/api/auth/login", data={"username": "admin", "password": "nope"})
    assert r.status_code == 401


def test_admin_routes_require_admin(client, fire):
    assert client.get("/api/admin/users").status_code == 401
    assert client.get("/api/admin/users", headers=fire).status_code == 403


def test_dispatch_rejects_unknown_device(client):
    assert _dispatch(client, device_id="bogus").status_code == 401


def test_dispatch_accepts_registered_device(client):
    r = _dispatch(client)
    assert r.status_code == 200 and r.json()["status"] == "received"


def test_duplicate_alert_is_stored_and_broadcast_once(client, fire):
    with _ws(client, fire) as ws:
        a = _dispatch(client, category="fire", client_event_id="dup-1")
        b = _dispatch(client, category="fire", client_event_id="dup-1")
        assert a.json()["status"] == "received"
        assert b.status_code == 200 and b.json()["status"] == "duplicate"
        assert b.json()["id"] == a.json()["id"]
        first = ws.receive_json()
        assert first["id"] == a.json()["id"]
        _dispatch(client, category="fire", client_event_id="dup-2")   # a later, different alert
        assert ws.receive_json()["id"] != first["id"]                 # nothing was queued for the duplicate


def test_old_alert_is_flagged_stale_but_still_delivered(client, fire):
    from datetime import datetime, timedelta, timezone
    old = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    with _ws(client, fire) as ws:
        _dispatch(client, category="fire", timestamp=old, client_event_id="old-1")
        assert ws.receive_json()["stale"] is True
        _dispatch(client, category="fire", client_event_id="fresh-1")
        assert ws.receive_json()["stale"] is False


def _ws(client, headers):
    """Open an authenticated responder WebSocket (context manager)."""
    import contextlib

    @contextlib.contextmanager
    def cm():
        with client.websocket_connect("/ws/responder") as ws:
            ws.send_json({"type": "auth", "token": headers["Authorization"].split()[1]})
            assert ws.receive_json()["type"] == "auth_ok"
            yield ws
    return cm()


def _make_user(client, admin, name, role, pw="longenough1"):
    r = client.post("/api/admin/users", json={"username": name, "password": pw, "role": role}, headers=admin)
    assert r.status_code == 201, r.text
    return _login(client, name, pw)


def _uid(client, admin, name):
    return next(u["id"] for u in client.get("/api/admin/users", headers=admin).json() if u["username"] == name)


def test_broadcast_is_role_filtered_and_has_created_at(client, fire, police):
    with _ws(client, fire) as wf, _ws(client, police) as wp:
        _dispatch(client, category="fire")
        msg = wf.receive_json()
        assert msg["type"] == "emergency_alert"
        assert msg["category"] == "fire"
        assert msg["created_at"]                       # CAD UI wait-timer reads this
        assert msg["location"]["address"]
        # police must not have received the fire alert: next thing they get is their own
        _dispatch(client, category="police")
        assert wp.receive_json()["category"] == "police"


def test_ws_admin_receives_every_category(client, admin):
    with _ws(client, admin) as wa:
        _dispatch(client, category="fire")
        _dispatch(client, category="health")
        assert [wa.receive_json()["category"], wa.receive_json()["category"]] == ["fire", "health"]


def test_ws_role_query_param_is_ignored(client, fire):
    token = fire["Authorization"].split()[1]
    with client.websocket_connect("/ws/responder?role=all") as ws:
        ws.send_json({"type": "auth", "token": token})
        assert ws.receive_json()["role"] == "fire_responder"
        _dispatch(client, category="police")
        _dispatch(client, category="fire")
        assert ws.receive_json()["category"] == "fire"      # police alert never delivered


def _assert_ws_closed_4401(ws):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect) as exc:
        ws.receive_json()
    assert exc.value.code == 4401


def test_ws_unauthenticated_is_rejected_and_gets_nothing(client):
    with client.websocket_connect("/ws/responder?role=all") as ws:
        ws.send_json({"type": "ping"})                      # not an auth message
        _assert_ws_closed_4401(ws)
    assert _dispatch(client, category="fire").status_code == 200   # nothing registered, no crash


def test_ws_garbage_and_expired_tokens_are_rejected(client):
    from backend.auth import create_access_token
    expired = create_access_token("responder_fire", "fire_responder", expires_hours=-1)
    for tok in ("garbage", expired):
        with client.websocket_connect("/ws/responder") as ws:
            ws.send_json({"type": "auth", "token": tok})
            _assert_ws_closed_4401(ws)


def test_ws_auth_timeout_closes(client, monkeypatch):
    from backend.routes import ws as wsmod
    monkeypatch.setattr(wsmod, "AUTH_TIMEOUT", 0.2)
    with client.websocket_connect("/ws/responder") as ws:
        _assert_ws_closed_4401(ws)


def test_ws_deactivated_user_cannot_connect(client, admin):
    ratelimit.reset()
    h = _make_user(client, admin, "ws_gone", "health_responder")
    assert client.patch(f"/api/admin/users/{_uid(client, admin, 'ws_gone')}", headers=admin).status_code == 200
    with client.websocket_connect("/ws/responder") as ws:
        ws.send_json({"type": "auth", "token": h["Authorization"].split()[1]})
        _assert_ws_closed_4401(ws)


def test_ack_first_wins_then_resolve_and_stats(client, admin, fire, police):
    base = client.get("/api/events/stats", headers=admin).json()
    eid = _dispatch(client, category="fire").json()["id"]
    assert client.get("/api/events/stats", headers=admin).json()["pending"] == base["pending"] + 1

    ack = client.patch(f"/api/events/{eid}/status", json={"status": "acknowledged"}, headers=fire)
    assert ack.status_code == 200
    second = client.patch(f"/api/events/{eid}/status", json={"status": "acknowledged"}, headers=admin)
    assert second.status_code == 409

    res = client.patch(f"/api/events/{eid}/status",
                       json={"status": "resolved", "notes": "contained"}, headers=fire)
    assert res.status_code == 200

    stats = client.get("/api/events/stats", headers=admin).json()
    assert stats["pending"] == base["pending"]                    # regression: pending after resolve
    assert stats["responded"] == base["responded"] + 1
    row = next(e for e in client.get("/api/events", headers=admin).json() if e["id"] == eid)
    assert row["outcome"] == "resolved" and row["responder_name"] == "responder_fire"


def test_cancelled_alert_does_not_broadcast(client, fire):
    with _ws(client, fire) as wf:
        _dispatch(client, outcome="cancelled")
        _dispatch(client, category="fire")          # sentinel
        assert wf.receive_json()["outcome"] == "activated"


def _patch(client, eid, headers, **body):
    return client.patch(f"/api/events/{eid}/status", json=body, headers=headers)


def test_status_wrong_category_is_forbidden(client, admin, police):
    eid = _dispatch(client, category="fire").json()["id"]
    assert _patch(client, eid, police, status="acknowledged").status_code == 403
    assert _patch(client, eid, police, status="resolved").status_code == 403
    row = next(e for e in client.get("/api/events", headers=admin).json() if e["id"] == eid)
    assert row["outcome"] == "activated"


def test_status_resolve_before_ack_is_409(client, fire):
    eid = _dispatch(client, category="fire").json()["id"]
    assert _patch(client, eid, fire, status="resolved").status_code == 409


def test_status_bogus_or_missing_is_400_and_unknown_event_404(client, fire):
    eid = _dispatch(client, category="fire").json()["id"]
    assert _patch(client, eid, fire, status="exploded").status_code == 400
    assert _patch(client, eid, fire).status_code == 400
    assert _patch(client, 999999, fire, status="acknowledged").status_code == 404


def test_status_responder_name_in_body_is_ignored(client, fire):
    eid = _dispatch(client, category="fire").json()["id"]
    r = _patch(client, eid, fire, status="acknowledged", responder_name="Chief Impostor")
    assert r.status_code == 200 and r.json()["responder"] == "responder_fire"


def test_status_ack_after_cancel_is_rejected(client, fire):
    eid = _dispatch(client, category="fire", outcome="cancelled").json()["id"]
    assert _patch(client, eid, fire, status="acknowledged").status_code == 409


def test_status_only_acknowledger_or_admin_resolves(client, admin, fire):
    ratelimit.reset()
    other = _make_user(client, admin, "fire2", "fire_responder")
    eid = _dispatch(client, category="fire").json()["id"]
    assert _patch(client, eid, fire, status="acknowledged").status_code == 200
    assert _patch(client, eid, other, status="resolved").status_code == 403
    assert _patch(client, eid, admin, status="resolved").status_code == 200
    assert _patch(client, eid, admin, status="resolved").status_code == 409   # no double resolve


def test_status_concurrent_acks_exactly_one_wins(client, fire):
    import threading
    ratelimit.reset()
    eid = _dispatch(client, category="fire").json()["id"]
    barrier = threading.Barrier(6)
    codes = []

    def go():
        barrier.wait()
        codes.append(_patch(client, eid, fire, status="acknowledged").status_code)

    threads = [threading.Thread(target=go) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [200] + [409] * 5


# --- timestamp hardening ----------------------------------------------------

def test_naive_garbage_and_future_timestamps_are_normalised(client, admin):
    from datetime import datetime, timezone, timedelta
    far = (datetime.now(timezone.utc) + timedelta(days=400)).isoformat()
    ids = {}
    for name, ts in {"naive": "2020-01-01T10:00:00", "garbage": "not-a-date", "future": far}.items():
        r = _dispatch(client, category="fire", timestamp=ts)
        assert r.status_code == 200
        ids[name] = r.json()
    assert ids["naive"]["timestamp"] == "2020-01-01T10:00:00+00:00"
    for name in ("garbage", "future"):
        t = datetime.fromisoformat(ids[name]["timestamp"])
        assert t.tzinfo is not None and abs((datetime.now(timezone.utc) - t).total_seconds()) < 60

    # ack the event that had a naive timestamp: stats must still work
    assert _patch(client, ids["naive"]["id"], admin, status="acknowledged").status_code == 200
    assert client.get("/api/events/stats", headers=admin).status_code == 200


def test_stats_tolerate_legacy_naive_timestamp_rows(client, admin):
    async def seed():
        async with database.async_session() as db:
            db.add(database.Event(timestamp="2021-05-05T05:05:05", keyword="x", outcome="acknowledged",
                                  responded_at="2021-05-05T05:05:09+00:00"))
            await db.commit()
    client.portal.call(seed)
    assert client.get("/api/events/stats", headers=admin).status_code == 200


def test_events_listed_newest_first_by_created_at_not_device_timestamp(client, admin):
    spoof = _dispatch(client, category="fire", timestamp="2099-01-01T00:00:00+00:00").json()["id"]
    real = _dispatch(client, category="fire").json()["id"]
    ids = [e["id"] for e in client.get("/api/events", headers=admin).json()]
    assert ids.index(real) < ids.index(spoof)


# --- JWT is re-checked against the DB ---------------------------------------

def test_deactivated_user_token_is_rejected(client, admin):
    ratelimit.reset()
    h = _make_user(client, admin, "soon_gone", "police_responder")
    assert client.get("/api/events", headers=h).status_code == 200
    assert client.patch(f"/api/admin/users/{_uid(client, admin, 'soon_gone')}", headers=admin).status_code == 200
    assert client.get("/api/events", headers=h).status_code == 401
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_token_role_claim_is_not_trusted(client):
    from backend.auth import create_access_token
    forged = {"Authorization": "Bearer " + create_access_token("responder_fire", "admin")}
    assert client.get("/api/admin/users", headers=forged).status_code == 403


# --- household signup gating -------------------------------------------------

_HOUSE = {"owner_name": "Gate Test", "address": "Somewhere", "lat": -1.9, "lng": 30.0, "phone": "+250"}


def test_household_signup_open_outside_production(client):
    ratelimit.reset()
    assert client.post("/api/auth/signup/household", json=_HOUSE).status_code == 200


def test_household_signup_in_production_requires_admin(client, admin, fire, monkeypatch):
    ratelimit.reset()
    monkeypatch.setenv("ENV", "production")
    monkeypatch.delenv("MTEAS_OPEN_HOUSEHOLD_SIGNUP", raising=False)
    url = "/api/auth/signup/household"
    assert client.post(url, json=_HOUSE).status_code == 401
    assert client.post(url, json=_HOUSE, headers={"Authorization": "Bearer junk"}).status_code == 401
    assert client.post(url, json=_HOUSE, headers=fire).status_code == 403
    r = client.post(url, json=_HOUSE, headers=admin)
    assert r.status_code == 200 and r.json()["device_token"].startswith("dev_")


def test_household_signup_production_opt_in_flag(client, monkeypatch):
    ratelimit.reset()
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("MTEAS_OPEN_HOUSEHOLD_SIGNUP", "1")
    assert client.post("/api/auth/signup/household", json=_HOUSE).status_code == 200


# --- rate limiter proxy hops --------------------------------------------------

def _req(xff=None, peer="9.9.9.9"):
    from types import SimpleNamespace
    headers = {"x-forwarded-for": xff} if xff else {}
    return SimpleNamespace(headers=headers, client=SimpleNamespace(host=peer))


def test_client_ip_trusted_proxy_hops(monkeypatch):
    xff = "6.6.6.6, 1.1.1.1, 2.2.2.2"
    monkeypatch.delenv("MTEAS_TRUSTED_PROXY_HOPS", raising=False)
    assert ratelimit._client_ip(_req(xff)) == "2.2.2.2"        # default 1 = right-most
    monkeypatch.setenv("MTEAS_TRUSTED_PROXY_HOPS", "2")
    assert ratelimit._client_ip(_req(xff)) == "1.1.1.1"
    monkeypatch.setenv("MTEAS_TRUSTED_PROXY_HOPS", "0")
    assert ratelimit._client_ip(_req(xff)) == "9.9.9.9"        # header ignored
    monkeypatch.setenv("MTEAS_TRUSTED_PROXY_HOPS", "5")
    assert ratelimit._client_ip(_req(xff)) == "9.9.9.9"        # fewer entries than hops
    monkeypatch.setenv("MTEAS_TRUSTED_PROXY_HOPS", "1")
    assert ratelimit._client_ip(_req()) == "9.9.9.9"           # no header


def test_rate_limiter_evicts_expired_buckets():
    ratelimit.reset()
    ratelimit._hits[("login", "1.2.3.4")].append(0.0)
    ratelimit._hits[("login", "5.6.7.8")]                      # empty bucket
    ratelimit._sweep(ratelimit.WINDOW * 10)
    assert not ratelimit._hits
    ratelimit.reset()


# --- device heartbeat -------------------------------------------------------

def test_heartbeat_rejects_unknown_device(client):
    assert client.post("/api/devices/heartbeat", json={"device_id": "bogus"}).status_code == 401


def test_heartbeat_marks_device_online_in_admin_list(client, admin):
    ratelimit.reset()
    # a fresh household that has never been seen
    h = client.post("/api/auth/signup/household", json={
        "owner_name": "HB Test", "address": "Somewhere", "lat": -1.9, "lng": 30.0, "phone": "+250"}).json()
    row = next(x for x in client.get("/api/admin/households", headers=admin).json()
               if x["owner_name"] == "HB Test")
    assert row["status"] == "never" and row["last_seen"] is None

    assert client.post("/api/devices/heartbeat", json={"device_id": h["device_token"]}).status_code == 200
    row = next(x for x in client.get("/api/admin/households", headers=admin).json()
               if x["owner_name"] == "HB Test")
    assert row["status"] == "online" and row["seconds_since_seen"] < 5


def test_dispatch_also_counts_as_seen(client, admin):
    ratelimit.reset()
    _dispatch(client)
    row = next(x for x in client.get("/api/admin/households", headers=admin).json()
               if x["device_token"] == DEV_TOKEN)
    assert row["status"] == "online"


def test_device_goes_offline_after_window(client, admin, monkeypatch):
    monkeypatch.setenv("MTEAS_DEVICE_ONLINE_SECONDS", "0")
    import time as _t; _t.sleep(1.1)
    row = next(x for x in client.get("/api/admin/households", headers=admin).json()
               if x["device_token"] == DEV_TOKEN)
    assert row["status"] == "offline"


def test_device_me_rejects_unknown_or_missing_token(client):
    ratelimit.reset()
    assert client.get("/api/devices/me", headers={"X-Device-Token": "bogus"}).status_code == 401
    assert client.get("/api/devices/me").status_code == 401


def test_device_me_is_read_only_and_leaks_nothing(client, admin):
    ratelimit.reset()
    h = client.post("/api/auth/signup/household", json={
        "owner_name": "Me Test", "address": "Secret Street 9", "lat": -1.9, "lng": 30.0,
        "phone": "+250999"}).json()
    tok = h["device_token"]
    r = client.get("/api/devices/me", headers={"X-Device-Token": tok})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"household_name", "owner_name", "status", "last_seen"}
    assert body["household_name"] == "Me Test" and body["status"] == "never" and body["last_seen"] is None
    assert tok not in r.text and "Secret Street" not in r.text and "+250999" not in r.text
    # calling it (twice) must NOT mark the device as seen
    client.get("/api/devices/me", headers={"X-Device-Token": tok})
    row = next(x for x in client.get("/api/admin/households", headers=admin).json()
               if x["owner_name"] == "Me Test")
    assert row["status"] == "never" and row["last_seen"] is None
    # a heartbeat does, and /me then reports it
    assert client.post("/api/devices/heartbeat", json={"device_id": tok}).status_code == 200
    assert client.get("/api/devices/me", headers={"X-Device-Token": tok}).json()["status"] == "online"


# --- signup hardening -------------------------------------------------------

def _signup(client, username, role="fire_responder", password="longenough1"):
    return client.post("/api/auth/signup/responder",
                       json={"username": username, "password": password, "role": role})


def test_signup_cannot_create_admin(client):
    ratelimit.reset()
    assert _signup(client, "evil_admin", role="admin").status_code == 400
    assert client.post("/api/auth/login", data={"username": "evil_admin", "password": "longenough1"}).status_code == 401


def test_signup_rejects_short_password(client):
    assert _signup(client, "shorty", password="abc").status_code == 400


def test_signup_in_production_waits_for_admin_approval(client, admin, monkeypatch):
    ratelimit.reset()
    monkeypatch.setenv("ENV", "production")
    r = _signup(client, "new_medic", role="health_responder")
    assert r.status_code == 200 and r.json()["status"] == "pending"
    assert client.post("/api/auth/login", data={"username": "new_medic", "password": "longenough1"}).status_code == 401
    users = client.get("/api/admin/users", headers=admin).json()
    uid = next(u["id"] for u in users if u["username"] == "new_medic")
    assert client.patch(f"/api/admin/users/{uid}", headers=admin).status_code == 200   # toggles active
    assert client.post("/api/auth/login", data={"username": "new_medic", "password": "longenough1"}).status_code == 200


# --- rate limiting (keep last: it exhausts the login bucket) ----------------

def test_login_is_rate_limited(client):
    ratelimit.reset()
    codes = [client.post("/api/auth/login", data={"username": "admin", "password": "wrong"}).status_code
             for _ in range(12)]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429
    ratelimit.reset()


def test_the_device_code_never_reaches_a_responder_or_the_log(client, admin, police):
    """The code is the home's password: with it anyone can send alerts as that home."""
    ratelimit.reset()
    assert _dispatch(client, category="police").status_code == 200
    for head in (police, admin):
        listed = client.get("/api/events", headers=head)
        assert listed.status_code == 200
        assert DEV_TOKEN not in listed.text
    assert _dispatch(client, device_id="dev_not_a_home").status_code == 401
    logs = client.get("/api/admin/logs", headers=admin)
    assert logs.status_code == 200, logs.text
    assert DEV_TOKEN not in logs.text and "dev_not_a_home" not in logs.text
