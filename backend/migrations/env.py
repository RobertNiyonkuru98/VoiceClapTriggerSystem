"""Alembic environment (async-safe).

Two ways in:
  * the app calls `command.upgrade` from init_db() on startup and hands us its
    live connection via config.attributes["connection"];
  * the `alembic` CLI has no connection, so we open our own async engine.
The URL always comes from backend.database (DATABASE_URL), never alembic.ini.
"""
import asyncio

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from backend.database import Base, DATABASE_URL

config = context.config
target_metadata = Base.metadata


def _run(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata,
                      compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def _run_async() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as conn:
        await conn.run_sync(_run)
        await conn.commit()
    await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline (--sql) mode is not supported; run against a database.")

_conn = config.attributes.get("connection")
if _conn is not None:
    _run(_conn)
else:
    asyncio.run(_run_async())
