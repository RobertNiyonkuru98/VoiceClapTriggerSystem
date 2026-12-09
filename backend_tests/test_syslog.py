"""Persistent system log tests. Needs TEST_DATABASE_URL (a throwaway DB: it is dropped and recreated)."""
import asyncio
import os

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
if not TEST_DB:
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

os.environ["DATABASE_URL"] = TEST_DB
os.environ["MTEAS_JWT_SECRET"] = "test-secret"
os.environ.pop("ENV", None)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

from backend import database, ratelimit, syslog  # noqa: E402
from backend.main import app  # noqa: E402


async def _reset():
    async with database.engine.begin() as conn:
        await conn.run_sync(database.Base.metadata.drop_all)
        await conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    await database.engine.dispose()


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    # Pools from earlier modules/tests belong to closed event loops.
    database.engine.sync_engine.dispose(close=False)
    ratelimit.reset()
    monkeypatch.delenv("MTEAS_LOG_RETENTION", raising=False)
    syslog._memory.clear()
    yield
    database.engine.sync_engine.dispose(close=False)


@pytest.fixture
def fresh_db():
    asyncio.run(_reset())


def _admin(c):
    r = c.post("/api/auth/login", data={"username": "admin", "password": "admin123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _count():
    database.engine.sync_engine.dispose(close=False)
    async def go():
        async with database.engine.connect() as conn:
            return (await conn.execute(select(func.count(database.SystemLog.id)))).scalar()
    try:
        return asyncio.run(go())
    finally:
        database.engine.sync_engine.dispose(close=False)


def test_logs_survive_restart(fresh_db):
    with TestClient(app) as c:
        h = _admin(c)
        syslog.write_log("warn", "test", "before restart 1")
        syslog.write_log("INFO", "test", "before restart 2")
        c.post("/api/auth/login", data={"username": "admin", "password": "nope"})
    # "restart": lifespan exited (queue flushed), process memory lost, pool dead
    syslog._memory.clear()
    database.engine.sync_engine.dispose(close=False)
    with TestClient(app) as c:
        h = _admin(c)
        rows = c.get("/api/admin/logs", headers=h).json()
        msgs = [r["message"] for r in rows]
        assert "before restart 1" in msgs and "before restart 2" in msgs
        assert any("Failed login attempt" in m for m in msgs)
        # newest first, same shape the frontend expects
        assert rows[0]["id"] > rows[-1]["id"]
        assert set(rows[0]) == {"id", "severity", "source", "message", "ts"}
        warn = c.get("/api/admin/logs?severity=warn", headers=h).json()
        assert warn and all(r["severity"] == "WARN" for r in warn)
        assert next(r for r in rows if r["message"] == "before restart 1")["severity"] == "WARN"


def test_retention_prunes(fresh_db, monkeypatch):
    monkeypatch.setenv("MTEAS_LOG_RETENTION", "20")
    monkeypatch.setattr(syslog, "PRUNE_EVERY", 10)
    with TestClient(app) as c:
        h = _admin(c)
        for i in range(60):
            syslog.write_log("INFO", "flood", f"entry {i}")
        rows = c.get("/api/admin/logs", headers=h).json()
    assert len(rows) <= 30                      # pruned in steps of PRUNE_EVERY
    assert rows[0]["message"] == "entry 59"     # newest survive
    database.engine.sync_engine.dispose(close=False)
    # startup prune enforces the cap exactly
    with TestClient(app):
        pass
    assert _count() <= 20


def test_db_failure_does_not_break_requests(fresh_db, monkeypatch):
    async def boom(batch):
        raise RuntimeError("db down")
    with TestClient(app) as c:
        h = _admin(c)
        monkeypatch.setattr(syslog, "_insert", boom)
        assert c.post("/api/auth/login", data={"username": "admin", "password": "nope"}).status_code == 401
        assert c.post("/api/auth/login", data={"username": "admin", "password": "admin123"}).status_code == 200
        syslog.write_log("ERROR", "test", "while db write broken")
        # writer survives: a later write still reaches the DB
        monkeypatch.undo()
        syslog.write_log("INFO", "test", "after recovery")
        msgs = [r["message"] for r in c.get("/api/admin/logs", headers=h).json()]
        assert "after recovery" in msgs


def test_read_falls_back_to_memory_when_db_read_fails(fresh_db, monkeypatch):
    with TestClient(app) as c:
        h = _admin(c)
        syslog.write_log("ERROR", "test", "only in memory")

        # Break only the log query. (Breaking database.async_session would also break the
        # DB-checked JWT used to authenticate the admin, and the request would die before
        # reaching the endpoint: with the database fully down nobody can log in anyway.)
        def broken(*a, **k):
            raise RuntimeError("db down")
        monkeypatch.setattr(syslog, "select", broken)
        r = c.get("/api/admin/logs?severity=error", headers=h)
        assert r.status_code == 200
        assert [e["message"] for e in r.json()] == ["only in memory"]


def test_logs_are_admin_only(fresh_db):
    with TestClient(app) as c:
        assert c.get("/api/admin/logs").status_code == 401
        r = c.post("/api/auth/login", data={"username": "responder_fire", "password": "fire123"})
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        assert c.get("/api/admin/logs", headers=h).status_code == 403
        assert c.get("/api/admin/logs", headers=_admin(c)).status_code == 200
