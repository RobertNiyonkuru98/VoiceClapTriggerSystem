"""Alembic migration tests. Needs TEST_DATABASE_URL (a throwaway DB: the public schema is wiped)."""
import asyncio
import os

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
if not TEST_DB:
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)
os.environ["DATABASE_URL"] = TEST_DB
os.environ["MTEAS_JWT_SECRET"] = "test-secret"

from alembic.autogenerate import compare_metadata  # noqa: E402
from alembic.migration import MigrationContext  # noqa: E402
from sqlalchemy import inspect, text  # noqa: E402

from backend import database  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_pool():
    # Other test modules leave pooled connections bound to an event loop that is
    # already closed; forget them (without touching the dead sockets).
    database.engine.sync_engine.dispose(close=False)
    yield


async def _wipe():
    async with database.engine.begin() as conn:
        await conn.exec_driver_sql("DROP SCHEMA public CASCADE")
        await conn.exec_driver_sql("CREATE SCHEMA public")


def _run(coro_fn):
    async def go():
        try:
            return await coro_fn()
        finally:
            await database.engine.dispose()
    return asyncio.run(go())


def _migrate():
    async def go():
        async with database.engine.begin() as conn:
            await conn.run_sync(database._run_migrations)
    _run(go)


def _cols(table):
    async def go():
        async with database.engine.connect() as conn:
            return await conn.run_sync(lambda c: {x["name"] for x in inspect(c).get_columns(table)})
    return _run(go)


def test_fresh_database_gets_full_schema_and_matches_models():
    _run(_wipe)
    _migrate()

    async def check():
        async with database.engine.connect() as conn:
            version = (await conn.execute(text("select version_num from alembic_version"))).scalar()

            def drift(c):
                ctx = MigrationContext.configure(c, opts={"compare_type": True})
                return compare_metadata(ctx, database.Base.metadata)
            return version, await conn.run_sync(drift)

    version, diff = _run(check)
    assert version == "0003"
    # If this fails you changed a model without writing a migration:
    #   alembic revision --autogenerate -m "what changed"
    assert diff == [], f"models and migrations have drifted: {diff}"


def test_migration_is_idempotent():
    _migrate()
    _migrate()      # second run is a no-op, must not raise


def test_legacy_database_is_upgraded_in_place_without_losing_data():
    """A DB made by the old create_all()+ALTER code: no alembic_version, missing newer columns."""
    _run(_wipe)

    async def legacy():
        async with database.engine.begin() as conn:
            await conn.exec_driver_sql("""CREATE TABLE users (id SERIAL PRIMARY KEY, username VARCHAR NOT NULL,
                password_hash VARCHAR NOT NULL, role VARCHAR NOT NULL, is_active INTEGER NOT NULL,
                created_at TIMESTAMPTZ NOT NULL)""")
            await conn.exec_driver_sql("CREATE UNIQUE INDEX ix_users_username ON users (username)")
            await conn.exec_driver_sql("CREATE INDEX ix_users_id ON users (id)")
            await conn.exec_driver_sql("""CREATE TABLE households (id SERIAL PRIMARY KEY, owner_name VARCHAR NOT NULL,
                address VARCHAR NOT NULL, lat DOUBLE PRECISION NOT NULL, lng DOUBLE PRECISION NOT NULL,
                phone VARCHAR NOT NULL, device_token VARCHAR NOT NULL, created_at TIMESTAMPTZ NOT NULL)""")
            await conn.exec_driver_sql("CREATE UNIQUE INDEX ix_households_device_token ON households (device_token)")
            await conn.exec_driver_sql("CREATE INDEX ix_households_id ON households (id)")
            await conn.exec_driver_sql("""CREATE TABLE events (id SERIAL PRIMARY KEY, timestamp VARCHAR NOT NULL,
                keyword VARCHAR NOT NULL, clap_count INTEGER NOT NULL, category VARCHAR, outcome VARCHAR NOT NULL,
                household_id INTEGER REFERENCES households(id), device_id VARCHAR NOT NULL, dispatch_text VARCHAR,
                responder_name VARCHAR, responded_at VARCHAR, created_at TIMESTAMPTZ NOT NULL)""")
            await conn.exec_driver_sql("CREATE INDEX ix_events_id ON events (id)")
            await conn.exec_driver_sql("CREATE INDEX ix_events_timestamp ON events (timestamp)")
            await conn.exec_driver_sql("CREATE INDEX ix_events_household_id ON events (household_id)")
            await conn.exec_driver_sql("INSERT INTO users (username,password_hash,role,is_active,created_at) "
                                       "VALUES ('old_admin','x','admin',1,now())")
            await conn.exec_driver_sql("INSERT INTO households (owner_name,address,lat,lng,phone,device_token,created_at) "
                                       "VALUES ('Old Home','Addr',1,2,'p','dev_old',now())")
            await conn.exec_driver_sql("INSERT INTO events (timestamp,keyword,clap_count,outcome,device_id,created_at) "
                                       "VALUES ('2026-01-01T00:00:00','help',2,'activated','dev_old',now())")
    _run(legacy)
    assert "last_seen" not in _cols("households")

    _migrate()

    assert "last_seen" in _cols("households")
    assert {"modifier_phrase", "responder_notes"} <= _cols("events")

    async def counts():
        async with database.engine.connect() as conn:
            return [(await conn.execute(text(f"select count(*) from {t}"))).scalar()
                    for t in ("users", "households", "events")]
    assert _run(counts) == [1, 1, 1]
