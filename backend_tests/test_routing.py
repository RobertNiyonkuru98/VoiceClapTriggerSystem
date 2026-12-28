"""Which responder consoles hear which alert."""
import asyncio
import os

import pytest

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402

from backend import database  # noqa: E402
from backend.main import app  # noqa: E402
from test_api import _dispatch, _login, _reset  # noqa: E402

SERVICES = {"police": "police123", "fire": "fire123", "health": "health123"}


@pytest.fixture(scope="module")
def client():
    database.engine.sync_engine.dispose(close=False)   # pooled by an earlier module's loop
    asyncio.run(_reset())
    with TestClient(app) as c:
        yield c
    database.engine.sync_engine.dispose(close=False)   # for the next module


@pytest.fixture(scope="module")
def tokens(client):
    return {s: _login(client, f"responder_{s}", pw)["Authorization"].split()[1]
            for s, pw in SERVICES.items()}


@pytest.mark.parametrize("category, expected", [
    ("police", {"police"}), ("danger", {"police"}), ("fire", {"fire"}),
    ("health", {"health"}), (None, {"police", "fire", "health"}),
])
def test_alert_reaches_only_its_service(client, tokens, category, expected):
    sockets = {}
    try:
        for service, token in tokens.items():
            ctx = client.websocket_connect("/ws/responder")
            ws = ctx.__enter__()
            sockets[service] = (ctx, ws)
            ws.send_json({"type": "auth", "token": token})
            assert ws.receive_json()["type"] == "auth_ok"
        alert = _dispatch(client, category=category).json()["id"]
        marker = _dispatch(client, category=None).json()["id"]      # everyone gets this one
        got = {s for s, (_, ws) in sockets.items() if ws.receive_json()["id"] == alert}
        assert got == expected, (marker, got)
    finally:
        for ctx, _ in sockets.values():
            ctx.__exit__(None, None, None)
