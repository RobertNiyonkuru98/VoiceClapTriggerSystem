"""Persistent system log.

write_log() is called synchronously from async routes, so it never touches the
database itself: it stamps the entry, appends it to an in-memory ring buffer
(the fallback shown if the DB is down) and puts it on an asyncio queue. A single
background writer task (started/stopped from the FastAPI lifespan) drains the
queue in order and inserts batches into `system_logs`. Any DB error is printed
and swallowed; logging can never block or fail a request.

The table is capped at MTEAS_LOG_RETENTION rows (default 5000): pruned at
startup and again every PRUNE_EVERY inserts.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import delete, select

from backend import database
from backend.settings import get_settings

MEMORY_LIMIT = 500        # ring-buffer size (fallback)
RETURN_LIMIT = 500        # max rows returned by GET /api/admin/logs
MAX_MESSAGE = 2000        # messages can embed user input (e.g. usernames)
QUEUE_MAX = 10_000        # beyond this, entries stay memory-only
BATCH = 100
PRUNE_EVERY = 100
FLUSH_TIMEOUT = 5.0

_memory: list[dict] = []
_counter = 0
_queue: Optional[asyncio.Queue] = None
_task: Optional[asyncio.Task] = None
_since_prune = 0


def retention() -> int:
    try:
        return get_settings().log_retention
    except ValueError:    # a bad value is reported at startup; never break logging over it
        return 5000


def write_log(severity: str, source: str, message: str) -> None:
    """Record an event. Synchronous, non-blocking, never raises."""
    global _counter
    try:
        _counter += 1
        entry = {
            "id": _counter,
            "severity": str(severity).upper(),
            "source": str(source),
            "message": str(message)[:MAX_MESSAGE],
            "ts": datetime.now(timezone.utc),
        }
        _memory.append(entry)
        if len(_memory) > MEMORY_LIMIT:
            del _memory[0]
        if _queue is not None:
            _queue.put_nowait(entry)
    except Exception as exc:  # incl. QueueFull
        print(f"[syslog] write_log not queued for DB: {exc!r}")


def _public(e: dict) -> dict:
    return {"id": e["id"], "severity": e["severity"], "source": e["source"],
            "message": e["message"], "ts": e["ts"].isoformat()}


async def prune() -> None:
    """Delete everything but the newest `retention()` rows."""
    async with database.async_session() as db:
        cutoff = (await db.execute(
            select(database.SystemLog.id).order_by(database.SystemLog.id.desc())
            .offset(retention()).limit(1))).scalar()
        if cutoff is not None:
            await db.execute(delete(database.SystemLog).where(database.SystemLog.id <= cutoff))
            await db.commit()


async def _insert(batch: list[dict]) -> None:
    global _since_prune
    async with database.async_session() as db:
        db.add_all([database.SystemLog(ts=e["ts"], level=e["severity"], source=e["source"],
                                       message=e["message"]) for e in batch])
        await db.commit()
    _since_prune += len(batch)
    if _since_prune >= PRUNE_EVERY:
        _since_prune = 0
        await prune()


async def _writer(q: asyncio.Queue) -> None:
    while True:
        batch = [await q.get()]
        while len(batch) < BATCH and not q.empty():
            batch.append(q.get_nowait())
        try:
            await _insert(batch)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[syslog] DB write failed ({len(batch)} entries kept in memory only): {exc!r}")
        finally:
            for _ in batch:
                q.task_done()


async def start() -> None:
    """Start the writer (call from the lifespan, after migrations)."""
    global _queue, _task, _since_prune
    await stop()
    try:
        await prune()
    except Exception as exc:
        print(f"[syslog] startup prune failed: {exc!r}")
    _since_prune = 0
    _queue = asyncio.Queue(maxsize=QUEUE_MAX)
    _task = asyncio.create_task(_writer(_queue))


async def flush(timeout: float = FLUSH_TIMEOUT) -> None:
    """Wait (bounded) until queued entries are written."""
    if _queue is None:
        return
    try:
        await asyncio.wait_for(_queue.join(), timeout)
    except asyncio.TimeoutError:
        print("[syslog] flush timed out")


async def stop() -> None:
    """Flush the queue, then stop the writer. Safe to call twice."""
    global _queue, _task
    if _task is None:
        return
    await flush()
    _task.cancel()
    try:
        await _task
    except BaseException:
        pass
    _task = _queue = None


async def read_logs(severity: Optional[str] = None) -> list[dict]:
    """Newest first. Falls back to the in-memory buffer if the DB is unavailable."""
    await flush(2.0)
    try:
        q = select(database.SystemLog).order_by(database.SystemLog.id.desc()).limit(RETURN_LIMIT)
        if severity:
            q = q.where(database.SystemLog.level == severity.upper())
        async with database.async_session() as db:
            rows = (await db.execute(q)).scalars().all()
        return [{"id": r.id, "severity": r.level, "source": r.source,
                 "message": r.message, "ts": r.ts.isoformat()} for r in rows]
    except Exception as exc:
        print(f"[syslog] read from DB failed, serving in-memory buffer: {exc!r}")
        entries = [e for e in _memory if not severity or e["severity"] == severity.upper()]
        return [_public(e) for e in reversed(entries)]
