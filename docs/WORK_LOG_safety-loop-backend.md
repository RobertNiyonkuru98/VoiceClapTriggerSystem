# Work log: safety loop, backend and web (feat/safety-loop-backend)

## What
- Button alerts (`keyword="button"`, `category="danger"`) work through `POST /api/dispatch` and show as "Button pressed".
- Fixed: the responder live feed filtered out `danger` alerts for police, and the admin "Police / Danger" filter missed them.
- `GET /api/devices/alerts/{id}` and `POST /api/devices/alerts/{id}/false-alarm` (device token, own household only).
- Responders can `PATCH` status `false_alarm`: from unacknowledged (any responder of the category), or from
  acknowledged (only that responder or an admin). From unacknowledged, `responder_name` records who closed it and
  `responded_at` stays empty. Optional `notes`.
- Escalation: `MTEAS_ESCALATE_SECONDS` (default 60, minimum 1), counted from server receipt (`created_at`).
  `escalated` is computed on read; `backend/escalation.py` also sends one `{"type":"escalation","id","category",
  "escalated":true}` WebSocket message to all responders and admins. It dispatches nothing.
- Stats: `false_alarm` count; false alarms are excluded from pending, responded, average response and the trend.
- Web: ESCALATED badge, "Mark false alarm" with a confirm step, a notice when the resident withdraws an alert.
- No migration (`outcome` is a free string).

Optional additions beyond the contract: `escalated` on the `emergency_alert` message, `source:"resident"` on the
false-alarm `status_update`, `false_alarm` in stats, `false_alarms` in the trend response.
`responder_unit` is Police, Fire, Health, or "Control room" when an admin accepted.

## Verified
- `pytest backend_tests`: 91 passed on a throwaway Postgres 16 (auth, other household 404, races, escalation, stats).
- `python -m unittest discover -s tests`: 119 run, OK (2 skipped). `ruff --select E9,F63,F7,F82`: clean.
- Frontend `npm ci`, `npm run lint` (3 warnings in code that was already there), `npm run build`.
- Browser run against the local backend: button alert, escalated badge, confirm/keep, responder false alarm,
  resident false alarm notice, admin overview count and alert logs.

## Not verified / limits
- Not run with the real device half, on Render, or against a production database.
- The browser run checked text and controls, not the look (no screenshots) or audible alarm.
- The "announced" set is in memory: after a restart a still-unacknowledged alert is announced again. With more
  than one backend instance, each would announce to its own clients (same as the existing WebSocket hub).
- The admin portal has no live socket; its logs show `escalated` when loaded.
- Admin log CSV export keeps the raw outcome value (`false_alarm`).
- `test_syslog.py::test_retention_prunes` failed once on a cold run (2 s log flush timeout on a slow disk), then
  passed on every rerun.
- A false alarm does not clear a countdown or screen on the device; the device half handles that.
