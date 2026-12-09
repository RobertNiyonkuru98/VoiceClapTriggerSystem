# Work log: centralised settings (`refactor/settings`)

**What:** every environment variable the backend reads now goes through `backend/settings.py`
(a validated pydantic `Settings` model) instead of ~15 scattered `os.getenv` calls.

**Why:** a typo like `MTEAS_LOG_RETENTION=abc` used to surface as a 500 on whichever request touched
it first. Now the app refuses to boot and prints every configuration problem in one message.

**Behaviour**
- `get_settings()` re-reads the environment on every call (cheap), so tests and operators can change a value
  at runtime exactly as before. Nothing is cached.
- `validate_startup()` runs when `backend.database` is first imported and again in the app lifespan. It checks
  types and ranges, that every `MTEAS_RL_*` rate-limit variable is an integer, and that production has
  `DATABASE_URL` and `MTEAS_JWT_SECRET`. All problems are reported together.
- No new dependency (pydantic is already required by FastAPI); `pydantic-settings` was deliberately not added.
- Variable names, defaults and meanings are unchanged. `README.md` env table remains the reference.

**Files:** new `backend/settings.py`, `backend_tests/test_settings.py` (14 tests); `os.getenv` replaced in
`main.py`, `database.py`, `auth.py`, `syslog.py`, `ratelimit.py`, `routes/{auth,admin,devices,dispatch}.py`.

**Verified:** 65 backend tests pass twice (51 existing + 14 new) against a throwaway Postgres; ruff clean;
a real `uvicorn` start with bad values exits with the combined message.
**Not verified:** a deploy on Render. Production boot checks run on the next deploy; if the log shows
"Invalid configuration", the message names the variable to fix.
