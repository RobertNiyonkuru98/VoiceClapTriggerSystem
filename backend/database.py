"""Database setup and SQLAlchemy models for MTEAS Postgres backend."""
from __future__ import annotations

import hashlib
import secrets
from typing import AsyncGenerator
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, Integer, String, Float, ForeignKey, DateTime, Index, false
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from dotenv import load_dotenv
from backend.settings import get_settings, validate_startup

load_dotenv()

# No credentials live in the source (see backend/settings.py): production must set
# DATABASE_URL; in development an unset value falls back to a passwordless local DB.
# Render's "postgres://" form is rewritten for asyncpg there too.
_cfg = validate_startup()   # fail fast, one readable message, before any other module reads settings
DATABASE_URL = _cfg.effective_database_url

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False)

Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False)
    is_active = Column(Integer, default=1, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

class Household(Base):
    __tablename__ = "households"
    
    id = Column(Integer, primary_key=True, index=True)
    owner_name = Column(String, nullable=False)
    address = Column(String, nullable=False)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    phone = Column(String, nullable=False)
    device_token = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    last_seen = Column(DateTime(timezone=True), nullable=True)   # last heartbeat/dispatch from the device
    # "mains" | "battery" | "battery_low", as the last heartbeat said; NULL = the device can not tell
    power = Column(String, nullable=True)
    sector = Column(String, nullable=True)     # "District, Sector": which community first responders are near
    # May a community first responder's link show the address? Off unless the household says so.
    share_address_with_volunteers = Column(Boolean, nullable=False, default=False, server_default=false())

class Event(Base):
    __tablename__ = "events"
    
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(String, nullable=False, index=True)
    keyword = Column(String, nullable=False)
    clap_count = Column(Integer, default=0, nullable=False)
    category = Column(String)
    modifier_phrase = Column(String)
    outcome = Column(String, default="activated", nullable=False)
    household_id = Column(Integer, ForeignKey("households.id"), index=True, nullable=True) # True for legacy compatibility
    device_id = Column(String, nullable=False, default="local") # Legacy support
    dispatch_text = Column(String)
    responder_name = Column(String)
    responded_at = Column(String)
    responder_notes = Column(String)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    # Device-generated key so a retried/replayed alert is stored and broadcast only once.
    client_event_id = Column(String, nullable=True)
    # What the resident answered after the alert: "yes"/"no" and "fire"/"medical"/"danger",
    # or "no_answer"; NULL = not asked (or not yet).
    answer_hurt = Column(String, nullable=True)
    answer_situation = Column(String, nullable=True)
    # A second service brought in by the answer accepts separately from the original one.
    also_responder_name = Column(String, nullable=True)
    also_responded_at = Column(String, nullable=True)

    __table_args__ = (
        Index("uq_events_device_client_event", "device_id", "client_event_id", unique=True),
    )


class TrustedPerson(Base):
    """Someone a household chose to be told about its alerts (at most 5, backend/people.py)."""
    __tablename__ = "trusted_people"

    id = Column(Integer, primary_key=True)
    household_id = Column(Integer, ForeignKey("households.id", ondelete="CASCADE"), index=True, nullable=False)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    relation = Column(String, nullable=False)
    share_address = Column(Boolean, nullable=False, default=False, server_default=false())
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class CommunityResponder(Base):
    """A volunteer in one sector. Receives nothing until an administrator approves them."""
    __tablename__ = "community_responders"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    phone = Column(String, unique=True, nullable=False)
    sector = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending", server_default="pending")  # approved | suspended
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class AlertLink(Base):
    """One person's link to one alert. Only the SHA-256 of the token is stored."""
    __tablename__ = "alert_links"

    id = Column(Integer, primary_key=True)
    event_id = Column(Integer, ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False)
    # exactly one of the two; removing the person removes their links
    trusted_id = Column(Integer, ForeignKey("trusted_people.id", ondelete="CASCADE"), nullable=True)
    volunteer_id = Column(Integer, ForeignKey("community_responders.id", ondelete="CASCADE"), nullable=True)
    token_hash = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    response = Column(String, nullable=True)     # "going" | "cant"
    responded_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("uq_alert_links_trusted", "event_id", "trusted_id", unique=True),
        Index("uq_alert_links_volunteer", "event_id", "volunteer_id", unique=True),
    )


class SystemLog(Base):
    """Persistent admin 'System Logs' (written by backend.syslog; capped by MTEAS_LOG_RETENTION)."""
    __tablename__ = "system_logs"

    id = Column(Integer, primary_key=True)
    ts = Column(DateTime(timezone=True), nullable=False, index=True)
    level = Column(String, nullable=False)
    source = Column(String, nullable=False)
    message = Column(String, nullable=False)


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 260_000)
    return salt.hex() + ":" + key.hex()

def verify_password(plain: str, stored: str) -> bool:
    try:
        salt_hex, key_hex = stored.split(":")
        salt = bytes.fromhex(salt_hex)
        key = hashlib.pbkdf2_hmac("sha256", plain.encode(), salt, 260_000)
        return secrets.compare_digest(key.hex(), key_hex)
    except Exception:
        return False

# Default seed accounts
_SEED_USERS = [
    ("admin",              "admin123",   "admin"),
    ("responder_health",   "health123",  "health_responder"),
    ("responder_police",   "police123",  "police_responder"),
    ("responder_fire",     "fire123",    "fire_responder"),
]

def _seed_plan() -> tuple[list[tuple[str, str, str]], bool]:
    """Return (users to seed, whether to seed the demo household).

    Development: the four demo accounts + demo household.
    Production (ENV=production): only `admin`, with MTEAS_ADMIN_PASSWORD (or a
    random password printed once to the log). Set MTEAS_SEED_DEMO=1 to also
    seed the demo accounts/household on a public demo deployment.
    """
    cfg = get_settings()
    if not cfg.is_production:
        return _SEED_USERS, True
    admin_pw = cfg.admin_password
    if not admin_pw:
        admin_pw = secrets.token_urlsafe(12)
        print(f"[DB] MTEAS_ADMIN_PASSWORD not set - generated one-time admin password: {admin_pw}")
    users = [("admin", admin_pw, "admin")]
    demo = cfg.seed_demo
    if demo:
        users += [u for u in _SEED_USERS if u[0] != "admin"]
    return users, demo


def _run_migrations(sync_conn) -> None:
    """Bring the schema to the latest Alembic revision (sync; run via run_sync)."""
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.attributes["connection"] = sync_conn
    command.upgrade(cfg, "head")


async def init_db() -> None:
    """Apply migrations, then seed users/households on first run."""
    async with engine.begin() as conn:
        await conn.run_sync(_run_migrations)

    async with async_session() as db:
        from sqlalchemy import select, func
        
        # Seed users if empty (plan computed lazily: it may generate a password)
        plan = None
        result = await db.execute(select(func.count(User.id)))
        if result.scalar() == 0:
            plan = _seed_plan()
            users, _ = plan
            for uname, pw, role in users:
                db.add(User(username=uname, password_hash=_hash_password(pw), role=role))
            await db.commit()
            print("[DB] Seed users created in PostgreSQL.")
            
        # Seed a dummy household for map testing (dev / demo only)
        result = await db.execute(select(func.count(Household.id)))
        if result.scalar() == 0 and (plan or _seed_plan())[1]:
            db.add(Household(
                owner_name="Test Home (Rwanda)",
                address="KN 3 Ave, Kigali, Rwanda",
                lat=-1.9441,
                lng=30.0619,
                phone="+250 788 000 000",
                device_token="dev_kigali_123"
            ))
            await db.commit()
            print("[DB] Seed household created.")


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session
