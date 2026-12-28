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
run 3 reconnects and flushes. Press CANCEL (or Esc / Space) in any countdown to see "Cancelled - no one was alerted".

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

Live feedback (observe-only; optional fields / new types, old clients ignore them):
- `{"type":"level","value":0..1,"threshold":0..1|null,"source":"mic|calibration"}` ~10/s while the listener runs (peak of each 100 ms); calibration frames keep `value` and add `source:"calibration"`.
- `{"type":"heard","stage":"keyword|modifier","text":"...","matched":bool,"ts":epoch}` for every non-empty recognised phrase (matched = keyword found / modifier maps to a category).
- `{"type":"window","name":"keyword|claps|modifier|idle","seconds_left":number|null}`; `seconds_left: 0` = capture finished, the recogniser is working.
- `{"type":"mic","status":"live|simulated|unavailable|error","name":str|null,"detail"?:str}` on connect and on change.
`npm run mock` emits all four (`MOCK_MIC=simulated|unavailable|error npm run mock` to see the other chips).

Real-bridge check: `python -m pi.node --simulate --no-gpio --ui-port 8770 ...` now stays up for the UI (without `--ui-port`, `--simulate` still runs one scripted emergency and exits).
`device/test/bridge_frames.test.js` replays frames recorded from that run (`scripts/ui_bridge_smoke.py --record`).

## Run the node with a REAL microphone (Windows, no `--simulate`)

`--simulate` has no microphone: the device screen shows the chip **"Simulated (no mic)"** and the level meter stays empty.
To hear real sound and speech:

1. **Python 3.11 or 3.12, 64-bit** (use the same interpreter for every step). In PowerShell, from the repo root:
   ```powershell
   python -m pip install pyaudio SpeechRecognition websockets pyttsx3   # pip wheels; no compiler needed on Windows
   # (requirements-pi.txt also lists gpiozero: Raspberry Pi only, skip it on Windows and pass --no-gpio)
   ```
   If `pyaudio` fails to install, you are probably on a Python version without a wheel yet: use 3.11/3.12.
2. **Check the microphone first** (list inputs, then a 5 s live level bar):
   ```powershell
   python scripts/mic_check.py            # lists devices, asks for an index
   python scripts/mic_check.py 1          # or test index 1 directly (--default = system default)
   ```
   Speak or clap: the `####` bar must move. Note the index of the right microphone.
3. **Start the node without `--simulate`:**
   ```powershell
   python -m pi.node --ui-port 8770 --no-gpio --backend-url https://YOUR-BACKEND --device-token YOUR_TOKEN
   ```
4. Open the device screen (`npm run dev`, http://127.0.0.1:5174). In the setup wizard (step 2) pick the microphone from the
   list (the same index `mic_check.py` printed) and press **Calibrate**; or leave "System default".
5. Press **Start listening**. The chip must say **Mic live - <name>**; the level bar moves with sound and the word
   switches between **Quiet** and **Hearing sound**. Say the keyword: **Heard "..." matched / not matched** appears.

Notes
- The default keyword recogniser is **Google (`recognize_google`) and needs internet**. Without internet the phrase
  is never recognised: the level bar still moves, but nothing appears under **Heard**. `vosk` (offline) must be installed and configured separately.
- While a phrase is being recognised (up to a few seconds) no audio is read, so the bar pauses; the screen then says
  **Recognising speech...** / **Waiting for audio**. That is expected.
- Audio is not recorded or stored by this feature; only a 0..1 level and the recognised text reach the (local) screen.

### Troubleshooting

| Symptom | What to do |
|---|---|
| Wizard lists **no devices** / `mic_check.py` says "No input devices found" | Plug in or enable a microphone (Settings > System > Sound > Input). WSL has no audio: use Windows Python. |
| Chip says **Mic unavailable** or `Listener error: ... Invalid input device` | Wrong index. Run `mic_check.py --list`, pick an input index, re-select it in the wizard / Settings. |
| `Permission denied` / `mic_check.py` opens but shows **no signal** | Windows Settings > Privacy & security > **Microphone**: turn on *Microphone access*, *Let apps access your microphone* and *Let desktop apps access your microphone*. Close Teams/Zoom/OBS that may hold the device. |
| Bar moves but it is the **wrong microphone** (e.g. a webcam or virtual device) | Select the intended index in the wizard, or change the Windows default input device. |
| Bar always **Quiet** / claps never register | The clap **threshold is too high** (marked as a line on the bar). Move closer, raise the input volume, then run **Calibrate** in a quiet room; or lower the threshold in Settings. |
| Bar moves, **Heard** stays empty | No internet (Google engine), or speech too short/quiet. Check the node log for `Listener error`. |
| Chip says **Simulated (no mic)** | The node was started with `--simulate`. Restart without it. |

## Safety loop (HELP button and alert follow-up)
- UI to engine: `{"type":"button"}` (HELP button or key H: same 8 s cancellable countdown) and `{"type":"false_alarm"}`.
- Engine to UI: `{"type":"alert","status":"sending|queued|failed|sent|accepted|escalated|resolved|cancelled|false_alarm","event_id":int|null,"unit":str|null}`; also sent on connect while an alert is active.
- Screen lines live in `src/lib/alertText.js`, spoken lines in `mteas/messages.py`. Only `accepted` may say help is coming.
- Optional GPIO HELP button: `python -m pi.node ... --help-pin 27`.
