"""CORS: the web app and the Windows desktop app are accepted, look-alikes are not.

No database needed: preflight requests never reach a route.
"""
import pytest
from fastapi.testclient import TestClient

from backend.main import _cors_origins, app


def _preflight(origin):
    return TestClient(app).options(
        "/api/auth/login",
        headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
    )


@pytest.mark.parametrize("origin", ["https://voice-clap-trigger-system.vercel.app", "http://tauri.localhost"])
def test_allowed_origins(origin):
    res = _preflight(origin)
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("origin", ["https://example.com", "http://evil.tauri.localhost",
                                    "http://tauri.localhost.example.com", "http://tauri.localhost:8080"])
def test_other_origins_refused(origin):
    res = _preflight(origin)
    assert res.status_code == 400
    assert "access-control-allow-origin" not in res.headers


def test_production_defaults(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.delenv("MTEAS_CORS_ORIGINS", raising=False)
    assert _cors_origins() == ["https://voice-clap-trigger-system.vercel.app", "http://tauri.localhost"]
