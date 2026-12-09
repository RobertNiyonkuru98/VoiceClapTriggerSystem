"""Settings module: parsing, defaults and fail-fast validation. No database needed."""
import pytest

from backend import settings as st

ALL_VARS = [
    "ENV", "DATABASE_URL", "MTEAS_JWT_SECRET", "MTEAS_CORS_ORIGINS", "MTEAS_ADMIN_PASSWORD",
    "MTEAS_SEED_DEMO", "MTEAS_SIGNUP_AUTO_APPROVE", "MTEAS_OPEN_HOUSEHOLD_SIGNUP",
    "MTEAS_ALLOW_UNREGISTERED_DEVICES", "MTEAS_LOG_RETENTION", "MTEAS_TRUSTED_PROXY_HOPS",
    "MTEAS_DEVICE_ONLINE_SECONDS", "MTEAS_STALE_ALERT_SECONDS",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for v in ALL_VARS:
        monkeypatch.delenv(v, raising=False)
    for v in list(__import__("os").environ):
        if v.startswith("MTEAS_RL_"):
            monkeypatch.delenv(v, raising=False)


def test_defaults():
    s = st.get_settings()
    assert not s.is_production and s.log_retention == 5000 and s.trusted_proxy_hops == 1
    assert s.device_online_seconds == 180 and s.cors_origins_extra == []
    assert s.effective_database_url == st.DEV_DATABASE_URL


def test_values_are_read_fresh_each_call(monkeypatch):
    monkeypatch.setenv("MTEAS_DEVICE_ONLINE_SECONDS", "7")
    assert st.get_settings().device_online_seconds == 7
    monkeypatch.setenv("MTEAS_DEVICE_ONLINE_SECONDS", "9")
    assert st.get_settings().device_online_seconds == 9


@pytest.mark.parametrize("raw,expected", [("1", True), ("TRUE", True), (" yes ", True), ("0", False), ("", False), ("nope", False)])
def test_boolean_flags(monkeypatch, raw, expected):
    monkeypatch.setenv("MTEAS_SEED_DEMO", raw)
    assert st.get_settings().seed_demo is expected


def test_cors_extra_is_split_and_trimmed(monkeypatch):
    monkeypatch.setenv("MTEAS_CORS_ORIGINS", " https://a.example/ , ,https://b.example")
    assert st.get_settings().cors_origins_extra == ["https://a.example", "https://b.example"]


def test_database_url_is_rewritten_for_asyncpg(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@h/db")
    assert st.get_settings().effective_database_url == "postgresql+asyncpg://u:p@h/db"
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    assert st.get_settings().effective_database_url == "postgresql+asyncpg://u:p@h/db"


def test_startup_reports_every_problem_at_once(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("MTEAS_LOG_RETENTION", "abc")
    with pytest.raises(RuntimeError) as e:
        st.validate_startup()
    assert "log_retention" in str(e.value)

    monkeypatch.setenv("MTEAS_RL_LOGIN", "lots")
    with pytest.raises(RuntimeError) as e:
        st.validate_startup()
    msg = str(e.value)   # all of them in one message, not one per restart
    assert "log_retention" in msg and "MTEAS_RL_LOGIN" in msg and "DATABASE_URL" in msg and "MTEAS_JWT_SECRET" in msg


def test_startup_ok_in_production_when_configured(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@h/db")
    monkeypatch.setenv("MTEAS_JWT_SECRET", "s3cret")
    assert st.validate_startup().is_production


def test_negative_and_zero_limits(monkeypatch):
    monkeypatch.setenv("MTEAS_LOG_RETENTION", "0")
    with pytest.raises(RuntimeError):
        st.validate_startup()
    monkeypatch.setenv("MTEAS_LOG_RETENTION", "5")
    monkeypatch.setenv("MTEAS_TRUSTED_PROXY_HOPS", "-1")
    with pytest.raises(RuntimeError):
        st.validate_startup()


def test_rate_limit_helper(monkeypatch):
    assert st.rate_limit("MTEAS_RL_X", 30) == 30
    monkeypatch.setenv("MTEAS_RL_X", "5")
    assert st.rate_limit("MTEAS_RL_X", 30) == 5
