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


def test_broadcast_is_role_filtered_and_has_created_at(client):
    with client.websocket_connect("/ws/responder?role=fire_responder") as wf, \
         client.websocket_connect("/ws/responder?role=police_responder") as wp:
        _dispatch(client, category="fire")
        msg = wf.receive_json()
        assert msg["type"] == "emergency_alert"
        assert msg["category"] == "fire"
        assert msg["created_at"]                       # CAD UI wait-timer reads this
        assert msg["location"]["address"]
        # police must not have received the fire alert: next thing they get is their own
        _dispatch(client, category="police")
        assert wp.receive_json()["category"] == "police"


def test_ack_first_wins_then_resolve_and_stats(client, admin, fire, police):
    base = client.get("/api/events/stats", headers=admin).json()
    eid = _dispatch(client, category="fire").json()["id"]
    assert client.get("/api/events/stats", headers=admin).json()["pending"] == base["pending"] + 1

    ack = client.patch(f"/api/events/{eid}/status", json={"status": "acknowledged"}, headers=fire)
    assert ack.status_code == 200
    second = client.patch(f"/api/events/{eid}/status", json={"status": "acknowledged"}, headers=police)
    assert second.status_code == 409

    res = client.patch(f"/api/events/{eid}/status",
                       json={"status": "resolved", "notes": "contained"}, headers=fire)
    assert res.status_code == 200

    stats = client.get("/api/events/stats", headers=admin).json()
    assert stats["pending"] == base["pending"]                    # regression: pending after resolve
    assert stats["responded"] == base["responded"] + 1
    row = next(e for e in client.get("/api/events", headers=admin).json() if e["id"] == eid)
    assert row["outcome"] == "resolved" and row["responder_name"] == "responder_fire"


def test_cancelled_alert_does_not_broadcast(client):
    with client.websocket_connect("/ws/responder?role=fire_responder") as wf:
        _dispatch(client, outcome="cancelled")
        _dispatch(client, category="fire")          # sentinel
        assert wf.receive_json()["outcome"] == "activated"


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
    assert client.patch(f"/api/admin/users/{uid}", headers=admin)  # toggles active.status_code == 200
    assert client.post("/api/auth/login", data={"username": "new_medic", "password": "longenough1"}).status_code == 200


# --- rate limiting (keep last: it exhausts the login bucket) ----------------

def test_login_is_rate_limited(client):
    ratelimit.reset()
    codes = [client.post("/api/auth/login", data={"username": "admin", "password": "wrong"}).status_code
             for _ in range(12)]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429
    ratelimit.reset()
