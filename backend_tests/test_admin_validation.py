"""Admin endpoint validation. Needs TEST_DATABASE_URL (throwaway DB, tables are dropped)."""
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

from backend import database, ratelimit  # noqa: E402
from backend.main import app  # noqa: E402


async def _reset():
    async with database.engine.begin() as conn:
        await conn.exec_driver_sql("DROP SCHEMA public CASCADE")
        await conn.exec_driver_sql("CREATE SCHEMA public")
    await database.engine.dispose()


@pytest.fixture(scope="module")
def admin():
    database.engine.sync_engine.dispose(close=False)   # pools left over from other modules
    asyncio.run(_reset())
    ratelimit.reset()
    with TestClient(app) as c:
        r = c.post("/api/auth/login", data={"username": "admin", "password": "admin123"})
        c.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
        yield c
    # leave no pool bound to this module's (now closed) event loop for the next module
    database.engine.sync_engine.dispose(close=False)


def test_admin_cannot_create_user_with_bogus_role(admin):
    r = admin.post("/api/admin/users", json={"username": "x1", "password": "longenough1", "role": "superuser"})
    assert r.status_code == 400


def test_admin_cannot_create_user_with_short_password(admin):
    r = admin.post("/api/admin/users", json={"username": "x2", "password": "abc", "role": "fire_responder"})
    assert r.status_code == 400


def test_admin_can_create_valid_user(admin):
    r = admin.post("/api/admin/users", json={"username": "x3", "password": "longenough1", "role": "fire_responder"})
    assert r.status_code == 201


def test_config_reports_real_cors_origins_not_wildcard(admin):
    origins = admin.get("/api/admin/config").json()["cors_origins"]
    assert "*" not in origins
    assert "https://voice-clap-trigger-system.vercel.app" in origins
