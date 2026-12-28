#!/usr/bin/env python3
"""Checks used by scripts/start-local.ps1: Python packages, speech model, PostgreSQL.

Never prints the database URL, user name or password (nor raw error texts, which
can contain them). Exit code 1 if anything is missing.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PACKAGES = ("fastapi", "uvicorn", "sqlalchemy", "asyncpg", "dotenv", "jose", "multipart",
            "alembic", "websockets", "pyaudio", "vosk", "pyttsx3")
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")

failed = False


def ok(text: str) -> None:
    print(f"  OK       {text}")


def missing(text: str, fix: str) -> None:
    global failed
    failed = True
    print(f"  MISSING  {text}\n           Fix: {fix}")


def check_packages() -> bool:
    absent = [p for p in PACKAGES if importlib.util.find_spec(p) is None]
    if absent:
        missing("Python packages: " + ", ".join(absent),
                r".venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-pi.txt")
        return False
    ok("Python packages")
    return True


def check_model() -> None:
    from mteas.speech import model_path
    if (Path(model_path()) / "am" / "final.mdl").is_file():
        ok("speech model")
    else:
        missing("offline speech model (voice would not work)",
                r".venv\Scripts\python.exe scripts\get_speech_model.py")


async def check_database(allow_remote: bool) -> None:
    import asyncpg
    from sqlalchemy.engine import make_url
    try:
        from backend.settings import validate_startup
        url = make_url(validate_startup().effective_database_url)
    except Exception as exc:
        missing(f"backend settings are not valid ({type(exc).__name__})",
                "check DATABASE_URL and the other settings in the .env file in the project folder")
        return
    host, port, name = url.host or "localhost", url.port or 5432, url.database
    where = f"{host}:{port}, database '{name}'"
    if host not in LOCAL_HOSTS and not allow_remote:
        missing(f"the database in your settings is not on this computer ({host})",
                "starting the backend would change that database. Point DATABASE_URL in .env at "
                "localhost, or add -AllowRemoteDb if you really mean it")
        return
    try:
        conn = await asyncpg.connect(host=host, port=port, user=url.username, password=url.password,
                                     database=name, ssl=url.query.get("ssl"), timeout=5)
        await conn.close()
    except asyncpg.InvalidPasswordError:
        missing(f"PostgreSQL refused the password ({where})", "correct DATABASE_URL in the .env file")
    except asyncpg.InvalidCatalogNameError:
        missing(f"the database does not exist ({where})",
                f'in psql or pgAdmin run: CREATE DATABASE "{name}";')
    except (OSError, asyncio.TimeoutError):
        missing(f"PostgreSQL does not answer ({where})",
                "start it: open Services and start 'postgresql' (or Get-Service postgresql* | Start-Service "
                "in an administrator PowerShell)")
    except Exception as exc:
        missing(f"cannot use the database ({where}): {type(exc).__name__}", "check DATABASE_URL in .env")
    else:
        ok(f"PostgreSQL reachable ({where})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-remote-db", action="store_true")
    args = ap.parse_args()
    if check_packages():
        check_model()
        asyncio.run(check_database(args.allow_remote_db))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
