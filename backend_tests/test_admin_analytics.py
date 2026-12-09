"""Admin analytics endpoints. Needs TEST_DATABASE_URL (throwaway DB, tables are dropped)."""
import asyncio
import os
from datetime import datetime, timedelta, timezone

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
if not TEST_DB:
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)
os.environ["DATABASE_URL"] = TEST_DB
os.environ["MTEAS_JWT_SECRET"] = "test-secret"
os.environ.pop("ENV", None)

from fastapi.testclient import TestClient  # noqa: E402

from backend import database, ratelimit  # noqa: E402
from backend.main import app  # noqa: E402

TREND = "/api/admin/analytics/trend"
WORKLOAD = "/api/admin/analytics/workload"


async def _reset():
    async with database.engine.begin() as conn:
        await conn.exec_driver_sql("DROP SCHEMA public CASCADE")
        await conn.exec_driver_sql("CREATE SCHEMA public")
    await database.engine.dispose()


@pytest.fixture(scope="module")
def client():
    database.engine.sync_engine.dispose(close=False)   # pools left over from other modules
    asyncio.run(_reset())
    ratelimit.reset()
    with TestClient(app) as c:
        yield c
    database.engine.sync_engine.dispose(close=False)


def _login(client, username, password):
    r = client.post("/api/auth/login", data={"username": username, "password": password})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def admin(client):
    return _login(client, "admin", "admin123")


@pytest.fixture(scope="module")
def responder(client, admin):
    r = client.post("/api/admin/users", headers=admin,
                    json={"username": "an_resp", "password": "longenough1", "role": "fire_responder"})
    assert r.status_code == 201
    return _login(client, "an_resp", "longenough1")


def _seed(client, rows):
    async def go():
        async with database.async_session() as db:
            for kw in rows:
                kw.setdefault("timestamp", "x")
                kw.setdefault("keyword", "help")
                db.add(database.Event(**kw))
            await db.commit()
    client.portal.call(go)


def _clear(client):
    async def go():
        async with database.async_session() as db:
            await db.execute(database.Event.__table__.delete())
            await db.commit()
    client.portal.call(go)


def _midday(days_ago):
    today = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
    return today - timedelta(days=days_ago)


# -- auth ---------------------------------------------------------------------

@pytest.mark.parametrize("url", [TREND, WORKLOAD])
def test_requires_auth(client, url):
    assert client.get(url).status_code == 401


@pytest.mark.parametrize("url", [TREND, WORKLOAD])
def test_forbidden_for_non_admin(client, responder, url):
    assert client.get(url, headers=responder).status_code == 403


# -- trend --------------------------------------------------------------------

def test_trend_zero_filled_when_empty(client, admin):
    _clear(client)
    body = client.get(TREND, headers=admin).json()
    assert body["days"] == 14 and body["total"] == 0
    assert len(body["series"]) == 14
    assert all(p["count"] == 0 and p["by_category"] == {} for p in body["series"])
    dates = [p["date"] for p in body["series"]]
    assert dates == sorted(dates)
    assert dates[-1] == datetime.now(timezone.utc).date().isoformat()


def test_trend_counts_by_day_and_category_and_excludes_cancelled(client, admin):
    _clear(client)
    _seed(client, [
        dict(created_at=_midday(0), category="fire", outcome="activated"),
        dict(created_at=_midday(0), category="health", outcome="resolved"),
        dict(created_at=_midday(0), category="fire", outcome="cancelled"),
        dict(created_at=_midday(2), category="fire", outcome="acknowledged"),
        dict(created_at=_midday(20), category="fire", outcome="activated"),   # outside 14d
    ])
    body = client.get(TREND, headers=admin).json()
    by_date = {p["date"]: p for p in body["series"]}
    today = _midday(0).date().isoformat()
    assert by_date[today]["count"] == 2
    assert by_date[today]["by_category"] == {"fire": 1, "health": 1}
    assert by_date[_midday(2).date().isoformat()]["count"] == 1
    assert by_date[_midday(1).date().isoformat()]["count"] == 0
    assert body["total"] == 3

    assert client.get(TREND + "?days=30", headers=admin).json()["total"] == 4


def test_trend_days_clamped(client, admin):
    assert len(client.get(TREND + "?days=0", headers=admin).json()["series"]) == 1
    assert len(client.get(TREND + "?days=-5", headers=admin).json()["series"]) == 1
    r = client.get(TREND + "?days=1000", headers=admin).json()
    assert r["days"] == 90 and len(r["series"]) == 90
    assert client.get(TREND + "?days=abc", headers=admin).status_code == 422


# -- workload -----------------------------------------------------------------

def test_workload_numbers(client, admin):
    _clear(client)
    base = _midday(1)

    def resp(seconds):
        return (base + timedelta(seconds=seconds)).isoformat()

    _seed(client, [
        # alice: acks at 4s, 10s (resolved), 20s (resolved) -> median 10, mean 11.3
        dict(created_at=base, outcome="acknowledged", responder_name="alice", responded_at=resp(4)),
        dict(created_at=base, outcome="resolved", responder_name="alice", responded_at=resp(10)),
        dict(created_at=base, outcome="resolved", responder_name="alice", responded_at=resp(20)),
        # bob: one ack at 6s; one garbage responded_at and one preceding creation
        # (both counted, but excluded from latency)
        dict(created_at=base, outcome="acknowledged", responder_name="bob", responded_at=resp(6)),
        dict(created_at=base, outcome="acknowledged", responder_name="bob", responded_at="not-a-date"),
        dict(created_at=base, outcome="acknowledged", responder_name="bob", responded_at=resp(-30)),
        # carol: no responded_at -> latency null
        dict(created_at=base, outcome="resolved", responder_name="carol", responded_at=None),
        # ignored: unacknowledged and cancelled rows
        dict(created_at=base, outcome="activated"),
        dict(created_at=base, outcome="cancelled", responder_name="alice", responded_at=resp(1)),
    ])
    data = client.get(WORKLOAD, headers=admin).json()
    rows = {r["responder"]: r for r in data}
    assert set(rows) == {"alice", "bob", "carol"}
    assert rows["alice"] == {"responder": "alice", "acknowledged": 3, "resolved": 2,
                             "median_response_seconds": 10.0, "mean_response_seconds": 11.3}
    assert rows["bob"]["acknowledged"] == 3 and rows["bob"]["resolved"] == 0
    assert rows["bob"]["median_response_seconds"] == 6.0 and rows["bob"]["mean_response_seconds"] == 6.0
    assert rows["carol"]["resolved"] == 1
    assert rows["carol"]["median_response_seconds"] is None and rows["carol"]["mean_response_seconds"] is None
    assert [r["responder"] for r in data] == ["alice", "bob", "carol"]   # busiest first, ties by name


def test_workload_empty(client, admin):
    _clear(client)
    assert client.get(WORKLOAD, headers=admin).json() == []
