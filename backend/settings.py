"""Central, validated configuration: every environment variable the backend reads.

`get_settings()` re-reads the environment on each call (it is cheap), so tests and
operators can change a value without re-importing modules. `validate_startup()` runs
once at boot and fails fast with ONE readable message listing every problem, instead
of a stray ValueError on the first request that happens to touch a bad value.

No third-party dependency beyond pydantic (already required by FastAPI).
"""
from __future__ import annotations

import os
from typing import Any, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError, field_validator

load_dotenv()   # a local .env feeds os.environ before anything reads it

_TRUE = ("1", "true", "yes", "on")
DEV_JWT_SECRET = "mteas-dev-secret-change-before-deploy"
DEV_DATABASE_URL = "postgresql+asyncpg://postgres@localhost/mteas"


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in _TRUE


class Settings(BaseModel):
    env: str = "development"
    database_url: str = ""
    jwt_secret: str = ""
    cors_origins_extra: list[str] = Field(default_factory=list)

    admin_password: str = ""
    seed_demo: bool = False
    signup_auto_approve: bool = False
    open_household_signup: bool = False
    allow_unregistered_devices: bool = False

    log_retention: int = 5000
    trusted_proxy_hops: int = 1
    device_online_seconds: int = 180
    stale_alert_seconds: int = 300
    escalate_seconds: int = 60
    app_url: str = ""            # the web app, for the links sent to trusted people
    link_minutes: int = 120      # how long such a link works
    sms_outbox: Optional[bool] = None   # show the simulated SMS outbox to admins; default: not in production

    @field_validator("log_retention")
    @classmethod
    def _retention_positive(cls, v: int) -> int:
        if v < 1:
            raise ValueError("must be >= 1")
        return v

    @field_validator("trusted_proxy_hops", "device_online_seconds", "stale_alert_seconds")
    @classmethod
    def _non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("must be >= 0")
        return v

    @field_validator("escalate_seconds", "link_minutes")
    @classmethod
    def _escalate_positive(cls, v: int) -> int:
        if v < 1:
            raise ValueError("must be >= 1")
        return v

    @property
    def is_production(self) -> bool:
        return self.env.strip().lower() == "production"

    @property
    def effective_app_url(self) -> str:
        default = ("https://voice-clap-trigger-system.vercel.app" if self.is_production
                   else "http://localhost:5173")
        return (self.app_url.strip() or default).rstrip("/")

    @property
    def outbox_visible(self) -> bool:
        return (not self.is_production) if self.sms_outbox is None else self.sms_outbox

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ
        raw: dict[str, Any] = {
            "env": e.get("ENV", "development"),
            "database_url": e.get("DATABASE_URL", ""),
            "jwt_secret": e.get("MTEAS_JWT_SECRET", ""),
            "cors_origins_extra": [o.strip().rstrip("/") for o in e.get("MTEAS_CORS_ORIGINS", "").split(",") if o.strip()],
            "admin_password": e.get("MTEAS_ADMIN_PASSWORD", ""),
            "seed_demo": _flag("MTEAS_SEED_DEMO"),
            "signup_auto_approve": _flag("MTEAS_SIGNUP_AUTO_APPROVE"),
            "open_household_signup": _flag("MTEAS_OPEN_HOUSEHOLD_SIGNUP"),
            "allow_unregistered_devices": _flag("MTEAS_ALLOW_UNREGISTERED_DEVICES"),
            "app_url": e.get("MTEAS_APP_URL", ""),
            "sms_outbox": _flag("MTEAS_SMS_OUTBOX") if e.get("MTEAS_SMS_OUTBOX", "").strip() else None,
        }
        # Numeric variables are only passed when set, so the field defaults apply otherwise.
        for field, var in (
            ("log_retention", "MTEAS_LOG_RETENTION"),
            ("trusted_proxy_hops", "MTEAS_TRUSTED_PROXY_HOPS"),
            ("device_online_seconds", "MTEAS_DEVICE_ONLINE_SECONDS"),
            ("stale_alert_seconds", "MTEAS_STALE_ALERT_SECONDS"),
            ("escalate_seconds", "MTEAS_ESCALATE_SECONDS"),
            ("link_minutes", "MTEAS_LINK_MINUTES"),
        ):
            if e.get(var, "").strip() != "":
                raw[field] = e[var]
        return cls(**raw)

    @property
    def effective_database_url(self) -> str:
        """DATABASE_URL normalised for asyncpg, or the passwordless dev fallback."""
        url = self.database_url or DEV_DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://") and "+asyncpg" not in url:
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url


def get_settings() -> Settings:
    return Settings.from_env()


def cors_origins() -> list[str]:
    """Allowed browser origins. Extra origins via MTEAS_CORS_ORIGINS (comma-separated)."""
    cfg = get_settings()
    # The second entry is the Windows desktop app (desktop/): Tauri serves it from this
    # fixed origin. `.localhost` names only ever resolve to the user's own machine.
    origins = ["https://voice-clap-trigger-system.vercel.app", "http://tauri.localhost"]
    if not cfg.is_production:
        origins += ["http://localhost:5173", "http://127.0.0.1:5173"]
    return origins + cfg.cors_origins_extra


def rate_limit(env_var: str, default: int) -> int:
    """Per-route request cap (requests/minute/IP); 0 disables the limit."""
    raw = os.environ.get(env_var, "").strip()
    return int(raw) if raw else default


def validate_startup() -> Settings:
    """Raise one RuntimeError listing every configuration problem."""
    problems: list[str] = []
    s: Settings | None = None
    try:
        s = Settings.from_env()
    except ValidationError as exc:
        problems += [f"{err['loc'][0]}: {err['msg']}" for err in exc.errors()]

    for var, val in os.environ.items():
        if var.startswith("MTEAS_RL_"):
            try:
                int(val)
            except ValueError:
                problems.append(f"{var}: '{val}' is not an integer")
    if os.environ.get("ENV", "").strip().lower() == "production":
        if not os.environ.get("DATABASE_URL"):
            problems.append("DATABASE_URL must be set when ENV=production")
        if os.environ.get("MTEAS_JWT_SECRET", "") in ("", DEV_JWT_SECRET):
            problems.append("MTEAS_JWT_SECRET must be set when ENV=production")
    if problems or s is None:
        raise RuntimeError("Invalid configuration:\n  - " + "\n  - ".join(problems))
    return s
