"""MTEAS Backend API — FastAPI entry point.

Exposes:
  - POST /api/dispatch   — receives emergency events from the PyQt device app
  - WS   /ws/responder   — real-time WebSocket push to responder browsers
  - /api/auth            — JWT login and account registration
  - /api/events          — event log, stats, and status updates
  - /api/admin           — admin-only user and household management
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend import escalation, syslog
from backend.database import init_db
from backend.settings import get_settings, validate_startup
from backend.routes.dispatch import router as dispatch_router
from backend.routes.events import router as events_router
from backend.routes.auth import router as auth_router
from backend.routes.ws import router as ws_router
from backend.routes.admin import router as admin_router
from backend.routes.devices import router as devices_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_startup()
    await init_db()
    await syslog.start()
    escalation_task = escalation.start()
    print("[MTEAS] Database initialised. Backend ready.")
    try:
        yield
    finally:
        await escalation.stop(escalation_task)
        await syslog.stop()


app = FastAPI(
    title="MTEAS Backend",
    description=(
        "Multi-Trigger Emergency Assistance System — backend API. "
        "Receives dispatch events from the PyQt device app, persists them in "
        "PostgreSQL, and broadcasts real-time alerts to connected responder browsers."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

def _cors_origins() -> list[str]:
    """Allowed browser origins. Extra origins via MTEAS_CORS_ORIGINS (comma-separated)."""
    cfg = get_settings()
    # The second entry is the Windows desktop app (desktop/): Tauri serves it from this
    # fixed origin. `.localhost` names only ever resolve to the user's own machine.
    origins = ["https://voice-clap-trigger-system.vercel.app", "http://tauri.localhost"]
    if not cfg.is_production:
        origins += ["http://localhost:5173", "http://127.0.0.1:5173"]
    return origins + cfg.cors_origins_extra


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router,     prefix="/api/auth",  tags=["Auth"])
app.include_router(dispatch_router, prefix="/api",       tags=["Dispatch"])
app.include_router(events_router,   prefix="/api",       tags=["Events"])
app.include_router(ws_router,                            tags=["WebSocket"])
app.include_router(admin_router,    prefix="/api/admin", tags=["Admin"])
app.include_router(devices_router,  prefix="/api",       tags=["Devices"])


@app.get("/", tags=["Health"])
async def health():
    # `commit` lets the deploy workflow confirm the NEW version is the one answering
    # (Render sets RENDER_GIT_COMMIT; it is null when running locally).
    return {"service": "MTEAS Backend", "version": "1.0.0", "status": "running",
            "commit": os.environ.get("RENDER_GIT_COMMIT")}
