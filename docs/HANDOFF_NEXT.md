# MTEAS handoff: where we are and what is next (updated 2026-12-18)

Read with `docs/PROGRESS.md`, `docs/HARDWARE_TRACK.md` and the work logs in `docs/WORK_LOG_*.md`.
Owner rules still apply: feature branches only, owner approves merges to `main`, no AI co-author trailer,
never paste secrets, never run Danger Zone endpoints on the live DB, work only inside the repo folder
(a stray `.git` in the home folder points at another org).

## State of `dev` (PRs #21-#28 merged, CI green, nothing in flight)
- #21 field-console UI refresh (tokens, responder workbench, token sweep, admin Overview with facts strip, framed map, incident drawer)
- #22 `pi/ui_server.py`: localhost WebSocket bridge, off unless `--ui-port` is given
- #23 `device/`: React device screen (Home, event timeline, Settings, hidden dev panel via `?dev=1`, 4-step setup wizard), mock server
- #24 `gui/theme.py`: restyled PyQt dashboard, kept as the fallback UI
- #25 handoff docs and the TinkerCAD bring-up sketch
- #26 `GET /api/devices/me` (header `X-Device-Token`, read-only, never writes `last_seen`), `mic_device_index` config, household name in the pill, `scripts/ui_bridge_smoke.py`
- #27 live feedback: bridge messages `level`, `heard`, `window`, `mic`; level meter, Heard strip, clap dots, window label and mic chip on Home; `scripts/mic_check.py`; listener got observation-only hooks
- #28 `device/kiosk/` (static server, Chromium kiosk launcher, systemd unit) and the progress tracker update

## How to run it locally (Windows PowerShell, repo root, `.venv` active)
1. Backend: `uvicorn backend.main:app --reload` (needs `pip install -r requirements.txt`; root `.env` with a real `DATABASE_URL`).
2. Engine with the REAL mic: `python -m pi.node --ui-port 8770 --no-gpio --backend-url http://localhost:8000 --device-token dev_kigali_123`
   (needs `pip install -r requirements-pi.txt`). `--simulate` means NO mic; use it only for the scripted flow.
3. Device screen: `cd device && npm install && npm run dev` (PowerShell only; WSL fails with permission errors). `npm run mock` replaces the engine.
4. Mic check first: `python scripts/mic_check.py`.
5. Web portals: `cd frontend && npm run dev`; logins in README (Test Accounts).

## Bridge protocol (ws://127.0.0.1:8770/ws, localhost origins only; full list in `pi/ui_server.py` and the work logs)
- Server to UI: `state`, `link`, `spool`, `event`, `config`, `level`, `heard`, `window`, `mic`, `mics`, `calibration`, `link_result`, `test_result`.
- UI to server: `cancel`, `start`, `stop`, `simulate`, `inject_keyword|claps|modifier`, `get_config`, `set_config`, `list_mics`, `calibrate`, `link_check`, `test_alert`.
- `test_alert` never posts to `/api/dispatch`. `simulate` and the inject commands go through the real engine, so an uncancelled countdown sends a real alert.
- While the Google keyword recogniser captures, the listener is not reading the mic, so `level` pauses ("Recognising speech..."). By design.

## Verified vs not
- Verified (by agents, in scratch environments): 119 unit tests, 79 backend tests, device lint/build/29 reducer tests, a 43-check bridge smoke run against a local backend and throwaway Postgres, a 15-check fake-mic run. CI green on every merge. I (the main session) checked the diffs and CI, not every test run.
- Verified by the owner in a browser: web portals and the device screen (mock/simulate) look right.
- NOT verified: a real microphone and real speech recognition (level scaling and the "Hearing sound" rule are guesses), a real Pi, the kiosk scripts, browser rendering of the live-feedback components, ESP32 build with real ESP-IDF, the deploy workflow on GitHub (needs a merge to `main`), `/api/devices/me` on Render (deploys with the next promotion).

## Known gaps and ideas
- Live clap count is observed from listener status lines; unverified without a mic.
- `household_name` equals `owner_name` (households have no separate display name). Add a field if wanted.
- PyQt fallback: Settings and Event Log tabs only got the global stylesheet; ring/state-word overlap bug seen in a screenshot; spinboxes render without arrows.
- Phase 4 optionals: TypeScript, TanStack Query, structlog, Doppler. PCB (HW-3) is a stretch.

## Next steps, in order
1. Owner runs the real-mic path above and reports what the meter, Heard line and clap dots do; tune the level scaling from that.
2. Owner: Vercel variables, SRS update, branch protection, `render.yaml` rename, password rotation (details below), then promote `dev` to `main`.
3. Hardware: TinkerCAD bring-up sketch, Pi (`--simulate`, then real mic, then kiosk), ESP32 stage 1 then stage 2 (see `docs/HARDWARE_TRACK.md`).
4. After ANY merge to `dev`: `ruff check --select E9,F63,F7,F82 backend backend_tests mteas pi tests`, `python -m unittest discover -s tests`, `pytest backend_tests -q`, `cd device && npm test`, scratch-copy `npm run build` for `frontend/` and `device/`, and confirm CI on the merge commit (`gh run list --branch dev`).

## Working agreements
- The owner authorised opening PRs and merging them into `dev` (after green CI, in dependency order, docs and code alike). `main` is the owner's call.
- No AI co-author trailer, no "Generated with" footer. Never paste secrets; mask device tokens. Do not run Danger Zone endpoints on the live DB.
- Sub-agents work in isolated worktrees, push a branch and open a PR; the main session verifies and merges, then removes the worktree (`git worktree remove -f -f ...` and delete its temp branch).
- Notes: `gh` is installed and signed in (SSH). The repo `node_modules` is Windows-only; build from a scratch copy. Playwright was not connected, so UI checks are by the owner. Never `pkill -f`.

## Owner-only steps and how to do them
### Vercel (confirm the frontend talks to the Render backend)
1. Vercel dashboard > project `voice-clap-trigger-system` > Settings > Environment Variables.
2. `VITE_API_URL` = `https://mteas-backend.onrender.com` (no trailing slash).
3. `VITE_WS_URL` = `wss://mteas-backend.onrender.com` (note `wss`).
4. Apply to Production (and Preview if you want previews to work), then Deployments > Redeploy (variables only apply to new builds).
5. Check: open the site, log in as admin; the browser console must show no CORS or WebSocket errors. Render free tier cold-starts in about 60 s.
6. Also set `MTEAS_CORS_ORIGINS_EXTRA` on Render if the Vercel URL is not already allowed.

### Other owner items
- Branch protection on `dev` and `main`: require the `backend`, `frontend`, `firmware` checks.
- Promote `dev` to `main` when happy (triggers the deploy check workflow).
- Rename the `render.yaml` database from `mteas-db` to `mteasdb` before any Blueprint re-sync.
- Rotate the old DB password if reused (it is in git history, commit cc04284).

### SRS: what to change in the old document
`docs/SRS_ADDENDUM.md` already covers FR7-9. The PDF SRS is older. Update it to match what is built:
- Architecture: three tiers plus a local device UI over a localhost WebSocket (draw it; add to Appendix B).
- New or changed requirements to add: setup wizard and device pairing; offline spool with original timestamps and 30 s retry;
  alert idempotency (`client_event_id`, duplicate response); stale-alert flag (> 300 s); device heartbeat and online/offline;
  409 on a second acknowledge; JWT on REST and WebSocket (close code 4401); rate limiting (dispatch 30/min); persistent system logs;
  analytics (alerts per day, responder workload); configuration fail-fast at startup.
- Safety requirements to state explicitly: 8 s cancellable countdown; a cancelled alert never reaches the backend; a node stopped mid-countdown sends rather than loses the alert.
- Non-functional: response target (alert on responder screen <= 8 s from trigger end) with how it is measured; device offline shown within 90 s; accessibility (keyboard, focus, touch targets); privacy (device token masked, never logged).
- Verification section: replace claims with the real numbers (backend tests, unit tests, 64 C checks with parity test, CI) and mark hardware items as "not yet verified on real parts".
- Remove outdated wording: desktop-only device, hard-coded database password, `*` CORS.
- Trace each FR to a test or a demo step (one table is enough).

## TinkerCAD note (why only the yellow LED lit)
The yellow LED (D9) is ON in IDLE and COLLECTING. The red LED (D8) only lights in COUNTDOWN and ALERT, which need two reads of the pot above 600 within 2.5 s. With the pot unwired (only one pin to A0) it never got there, so seeing only yellow is the expected result, not a script bug.
Use the bring-up sketch added to `docs/HARDWARE_TRACK.md` (HW-0) to prove each part first, then wire the pot to 5V / A0 (middle pin) / GND.

## Environment quirks
- Repo `node_modules` is Windows-only: build from a scratch copy with `npm ci`.
- Quote the repo path (spaces). Never `pkill -f`; use PID files. Check ports 8000, 5173, 8770 for stale servers.
- After Playwright runs delete `.playwright-mcp/`. Playwright was not connected in the last sessions, so UI checks were by the owner in a browser.
