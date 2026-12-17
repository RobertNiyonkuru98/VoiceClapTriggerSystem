# Work log - device UI bridge (feat/device-ui-bridge)

Local WebSocket bridge so a web UI can show/control the headless node.
`python -m pi.node ... --ui-port 8770` -> `ws://127.0.0.1:8770/ws`. Flag absent (default 0) = nothing changes.

## What was added
- `pi/ui_server.py`: `UiBridge` (transport-free: observes the node, runs commands) + `UiServer` (`websockets`, 127.0.0.1 only; Origin must be `http://localhost[:port]` / `http://127.0.0.1[:port]` or absent; Host must be loopback; path `/ws`).
- `pi/node.py`: `--ui-port` flag and start/stop wiring only. A failing UI start is logged and never stops the node.
- `requirements-pi.txt`: `websockets>=13` (only needed with `--ui-port`).
- `tests/test_ui_server.py`.

No change to the state machine, countdown, dispatch contract or `backend_client`.

## How it observes
- Engine: `system.on(...)` observer -> `state` / `event` messages. `sent`/`cancelled` states are held 3 s, then `idle`/`listening`.
- `event kind=sent|error` for backend results and `link` status come from the node's own log records (`mteas.node`: "backend: ..." and the on-change "heartbeat: ..."). No client wrapping, no extra heartbeats.
- `spool` count: `client.pending()` polled every 5 s and after each backend result.

## Behaviour notes / deviations (protocol names and fields unchanged)
- `link.household` is always `null`: no backend route returns a household name for a device token. `link_check` uses `POST /api/devices/heartbeat` (the only token-resolving route); note it updates `last_seen` for that household. `household` in `link_result` is also `null`.
- `state.claps`: only known after the clap step completes (no live clap progress is exposed by the engine). `collecting_claps` shows 0.
- `level` is only sent during `calibrate`. `calibrate` is refused (error + `calibration: error`) while listening; stop first.
- `simulate`, `inject_*` go through the REAL engine like the GUI's simulated mode: an uncancelled countdown POSTs a real alert. `inject_*` are ignored (error event) if the engine is not in the matching state or a countdown runs.
- `set_config` is validated as a whole (rejected with an error event if any key is bad), refused during a countdown, applied to the live config + keyword detector + client URL/token, and saved via `ConfigStore.save(--config path)`. Saving writes `device_token` to that file as the existing ConfigStore does. `device_token_masked` echoes are ignored.
- `test_alert` runs an isolated engine (config copy, 2 s countdown, null logger, no observers, no client). It touches neither the backend, the event log, nor the live engine.
- Token: only `****…last4` is ever sent; tokens are never logged by this module.
- `start`/`stop` create/stop a `Listener` on `node.listener`, as `Node.run` does.

## Verified (automated, no mic, no network beyond loopback)
Unit tests with a fake client: initial snapshot; cancel reaches engine; countdown numbers; token masking incl. write-only set; config validate/persist; bad JSON/unknown/malformed -> error event; inject flow; `test_alert` never touches the client (client raises on any use); `link_check` uses heartbeat only; link follows heartbeat log; calibrate/list_mics via injected hardware; real websocket: snapshot on connect, bad JSON, broadcast, foreign origin -> 403, non-loopback bind refused.

## Not verified
- Real microphone paths (`list_mics` via pyaudio, `calibrate`, `start`/`stop` with a real `Listener`).
- Running against the real backend (`link_check`) or on a Pi/Windows host; the React UI itself.
- Level scaling (`energy/5000`) is a guess to be tuned with real audio.
- `Origin`-less clients (curl etc.) are allowed because they are loopback-only; a hostile local process could connect.
