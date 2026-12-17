# MTEAS handoff: where we are and what is next (written 2026-12-17)

Read with `docs/PROGRESS.md`, `docs/HARDWARE_TRACK.md` and the work logs in `docs/WORK_LOG_*.md`.
Owner rules still apply: feature branches only, owner approves merges to `main`, no AI co-author trailer,
never paste secrets, never run Danger Zone endpoints on the live DB, work only inside the repo folder
(a stray `.git` in the home folder points at another org).

## Done and merged into `dev` (PRs #21-#24, CI green)
- Field-console UI refresh: tokens, responder workbench, token sweep, admin Overview (facts strip, framed map, incident drawer).
- `pi/ui_server.py`: optional localhost WebSocket bridge (`--ui-port`, off by default).
- `device/`: React device screen (Home, timeline, Settings, hidden dev panel, 4-step setup wizard) plus a mock server (`npm run mock`).
- `gui/theme.py`: restyled PyQt dashboard, kept as the fallback UI.

## In flight
- Branch `feat/device-integration` (sub-agent): `GET /api/devices/me` (read-only, no `last_seen` write), `mic_device_index`
  config + `set_config {mic}` support, household name in the linked pill, and a real end-to-end trial
  (`scripts/ui_bridge_smoke.py`). It opens a PR into `dev` and does NOT merge. Verify its report and CI, then merge.

## Known gaps after that PR (not yet done)
- Nobody has run the device UI against the real bridge in a browser with a real mic.
- Live clap count shows 0 while collecting unless the agent found a safe observation point.
- Pi node never run on a real Pi; ESP32 `main.c` never built with real ESP-IDF.
- Settings and Event Log tabs of the PyQt fallback only got the global stylesheet.
- Pi kiosk script (Chromium full-screen on boot) and a systemd unit for the UI are not written yet.

## Next tasks, in order
1. Merge `feat/device-integration` when green. After ANY merge to `dev` run: `ruff check --select E9,F63,F7,F82 backend backend_tests mteas pi tests`,
   `python -m unittest discover -s tests`, `pytest backend_tests -q`, `cd device && npm test`, and a scratch-copy `npm run build` for `frontend/` and `device/`.
2. Write `device/kiosk/` (Chromium `--kiosk` launcher + systemd unit) and document it in `docs/HARDWARE_TRACK.md`.
3. Finish the PyQt fallback tabs only if the web device screen is abandoned; otherwise leave it.
4. Phase 4 optionals: TypeScript, TanStack Query, structlog, Doppler.
5. Hardware (owner): see below.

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
