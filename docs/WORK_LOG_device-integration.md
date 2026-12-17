# Work log - device integration (feat/device-integration)

Branch from `origin/dev`. Closes the gaps between the Python bridge (`pi/ui_server.py`) and the React device app (`device/`), and proves they agree by driving the REAL node against a REAL local backend.

## Changed
- **Backend**: `GET /api/devices/me` (`backend/routes/devices.py`). Device token in header `X-Device-Token` (a GET has no body; query strings get logged). Returns `{household_name, owner_name, status, last_seen}` only. Read-only: never writes `last_seen`. Unknown/missing token -> 401. Rate limit `MTEAS_RL_DEVICE_ME` (60/min). `household_name` equals `owner_name` (a household has no separate display name). Documented in `README.md` ("Device endpoints"). Tests in `backend_tests/test_api.py` (401, shape, no secrets leaked, last_seen untouched, heartbeat then shows online).
- **Engine**: `Configuration.mic_device_index: Optional[int] = None` (None = system default, old config files load unchanged). `Listener`'s default stream factory now passes it to `PyAudioStream` (which already accepted `device_index`). State machine, 8 s window, dispatch contract, retry/spool untouched.
- **BackendClient**: new `whoami()` (GET /me; 404 -> message `unsupported`). Send/retry/spool paths untouched.
- **Bridge**: `set_config {mic}` (string id -> int, digits only, null/""/"default" -> default; validated, persisted, echoed as `config.mic`), used by `calibrate` and by the listener the bridge starts. `link_check` and a 60 s periodic link poll use `whoami()` and fill `household` (the node's own heartbeat is unchanged; no new `last_seen` writes). 404 -> `link_result {ok:false, error:"unsupported"}`. Live clap count: parsed from the Listener's status lines ("N clap(s) detected - need M") while in `collecting_claps` - observation only. Because status lines come only from a real mic listener, the live count is **unverified** (no mic here); with simulate/inject the count shows after the clap step as before.
- **Node**: `--simulate` together with `--ui-port` now stays up for the UI instead of running one scripted emergency and exiting (needed to drive it at all). `--simulate` alone is unchanged.
- **UI** (`device/`): the trial showed no component needed changing; the mock server now handles `mic` like the bridge, README protocol notes updated. New fixture test `device/test/bridge_frames.test.js` replays recorded real frames through the reducer/sentences.
- `scripts/ui_bridge_smoke.py`: protocol smoke client (see below).

## Mismatches found by the trial and fixed (in the bridge)
1. **A cancelled run showed "Alert sent".** The node POSTs the `cancelled` record too and logs `backend: delivered`; the bridge turned that into `event kind=sent`. The bridge now tracks the outcome of each post (queue filled by an observer registered before the node's) and only emits `sent` (with `data.category`) for real alerts; failures still emit `error`.
2. **`activation` fired at the wrong time/shape.** Bridge emitted it when the alert fired, with no seconds; the UI sentence means "countdown started - alert in N seconds". It is now emitted at countdown start with `data.seconds`/`data.category`.
3. `link.household` was always null -> now filled.
4. `--simulate --ui-port` exited after one scripted run (see above).
(Not a bug: `npm run check:mock` uses port 18770; do not run it while a node's UI is on that port.)

## Ran
Throwaway Postgres 16 (`initdb`, trust auth, port 54877, temp dir), local uvicorn backend (seeded `dev_kigali_123`), then
`python -m pi.node --simulate --no-gpio --countdown 3 --ui-port 18770 --backend-url http://127.0.0.1:18000 --device-token dev_kigali_123` and `scripts/ui_bridge_smoke.py`.
- Smoke result: **43/43 checks passed**: snapshot; link frame with household "Test Home (Rwanda)"; `/me` and `link_check` leave `last_seen` untouched; link_check good/bad token/bad URL; list_mics (0 devices, answered); set_config mic ok/rejected/null; calibrate (ends `error`: no mic/pyaudio here); simulate -> countdown 3,2,1,0 -> cancel -> idle with no activated row; simulate -> sent -> exactly one new activated event in the backend (fire, household linked); inject_* flow incl. out-of-sequence error; `test_alert` created NO event row and never touched the live engine; start/stop did not crash the bridge; bad JSON, unknown type, missing type, out-of-range config -> error events; Origin `http://evil.example` and `http://localhost.evil.example` -> 403, localhost/127.0.0.1 accepted; the full token never appears in any frame, node log, or backend log.
- `python -m unittest discover -s tests -p "test_*.py"`: 104 tests OK (2 skipped, pre-existing). `pytest backend_tests -q`: 79 passed. `ruff check --select E9,F63,F7,F82 .`: clean.
- `device/` in a scratch copy outside the repo (Node 20): `npm run lint` clean, `npm run build` ok, `npm test` 23 pass (14 existing + 9 fixture), `npm run check:mock` OK. `package-lock.json` unchanged.

## NOT verified
- Real microphone paths: `list_mics` with devices, `calibrate` success, `start`/`stop` with a real Listener, that the chosen `mic` index actually opens that device, and the live clap count.
- A real Raspberry Pi / GPIO / Chromium kiosk.
- Any browser rendering of the UI (layout, focus, contrast, animation); components were not rendered, only the reducer/sentences are exercised with real frames.
- Real (deployed) backend; the new route is not deployed. Older backend behaviour (`unsupported`) is unit-tested with fakes, not against an old server.
- Periodic link status vs the node's heartbeat can disagree briefly (both write the link state); in `--simulate` there is no heartbeat, only the `/me` poll.
- Outcome matching for the `sent` event is FIFO by arrival; two near-simultaneous posts on different threads could swap labels.
