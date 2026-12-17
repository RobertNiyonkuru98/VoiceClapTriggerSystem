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

## Protocol assumptions beyond the written spec

- Wizard step 2 sends `{"type":"set_config","config":{"mic":"<id>"}}` before `calibrate`, because `calibrate` carries no mic id.
- `set_config` may include `device_token` (write-only). The UI never stores the token: it lives only in the input field and is cleared after sending. The engine should reply with a `config` frame (masked token only).
- First run = a `config` frame whose `device_token_masked` is empty.
