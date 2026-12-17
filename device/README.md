# MTEAS device screen (web UI)

Standalone Vite + React app (JavaScript, no TypeScript) for the wall device. It talks to the local
Python engine over a WebSocket and is a **separate app** from `frontend/`. Tokens in `src/tokens.css`
are the locked E-Vuze tokens; no colour is defined anywhere else.

Engine endpoint: `ws://127.0.0.1:8770/ws` by default; override with `?ws=ws://host:port/path`
(only `ws://` / `wss://` accepted). Add `?dev=1` to show the Developer tab.
If the engine is down the screen shows "Device engine not reachable" and retries with backoff (1 s up to 15 s).

## Run on Windows (development)

```powershell
cd device
npm install
npm run mock      # terminal 1: mock engine on ws://127.0.0.1:8770/ws
npm run dev       # terminal 2: http://127.0.0.1:5174  (add ?dev=1 for the developer panel)
```

The mock starts with no device token, so the **setup wizard** opens first. In the wizard any
`http(s)://` URL with a token of 8+ characters passes the link check. `Auto-run full flow`
(Developer tab) cycles: run 1 expires and sends, run 2 goes offline and spools (badge shows),
run 3 reconnects and flushes. Press CANCEL (or Esc / Space) in any countdown to see "Cancelled - nothing was sent".

Other scripts: `npm run lint`, `npm run build`, `npm test` (reducer unit tests),
`npm run check:mock` (starts the mock and pushes every frame type through the reducer).

## Raspberry Pi kiosk

On a machine with Node 20+: `npm ci && npm run build`, then copy `dist/` to the Pi (or serve it from the engine).

```bash
# serve the build locally (any static server works)
npx vite preview --host 127.0.0.1 --port 5174 &
chromium-browser --kiosk --noerror-dialogs --disable-infobars --incognito \
  --check-for-update-interval=31536000 "http://127.0.0.1:5174/"
```

`--incognito` keeps nothing on disk. The Google Fonts import falls back to Georgia / system-ui / monospace
offline; to self-host Fraunces, Inter and Source Code Pro, place the font files in `public/` and swap the `@import`.

## Protocol notes (verified against the real Python bridge, see docs/WORK_LOG_device-integration.md)

- Wizard step 2 sends `{"type":"set_config","config":{"mic":"<id>"}}` before `calibrate`, because `calibrate` carries no mic id.
  The bridge converts the string id to a PyAudio device index (digits only; `null`/`""` = system default), saves it, uses it
  for `calibrate` and for the listener, and echoes it in the `config` frame as `mic` (string or `null`).
- `set_config` may include `device_token` (write-only). The UI never stores the token: it lives only in the input field and is cleared after sending. The bridge replies with a `config` frame (masked token only).
- First run = a `config` frame whose `device_token_masked` is empty.
- `link` / `link_result` carry `household` (from the backend's read-only `GET /api/devices/me`). An older backend without that route gives `link_result {ok:false, error:"unsupported"}`.
- Timeline: `activation` event = countdown started (`data.seconds`, `data.category`); `sent` event = the backend accepted a real alert (`data.category`). A cancelled run only produces `cancelled`.
- `state.claps` is updated live during the clap step when a real microphone listener runs (observed from the listener's status lines); it cannot be verified without a mic.

Real-bridge check: `python -m pi.node --simulate --no-gpio --ui-port 8770 ...` now stays up for the UI (without `--ui-port`, `--simulate` still runs one scripted emergency and exits).
`device/test/bridge_frames.test.js` replays frames recorded from that run (`scripts/ui_bridge_smoke.py --record`).
