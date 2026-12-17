# Work log - device live feedback (feat/device-live-feedback)

Owner feedback: with the real mic nothing shows that sound/speech is heard or which words were recognised; only the screen jumping between states. The owner also ran with `--simulate` (no mic) without any sign of that. This branch is **observe-only**: no change to the state machine, the 8 s cancel window, dispatch, backend_client retry/spool or detection thresholds.

## Engine (mteas/listener.py) - two optional hooks, default `None`
`Listener(..., on_heard=None, on_window=None)`; `on_mic_level` already existed. The recogniser result is reachable inside `run_cycle`, so no wrapping was needed: the hook is called right after the existing `recognizer(...)` call with the value that was already computed (`matched` = the existing `keyword_recognized(...)`; modifier `matched` = `system.modifier.classify(...) is not None`, a read-only call). Hooks are wrapped in try/except and never alter control flow. `on_mic_level` is now also called during the modifier capture (it was silent there). No threshold, window length, flush or inject logic changed.

## Bridge (pi/ui_server.py, pi/node.py)
- `level {value, threshold, source}`: Listener's `on_mic_level` -> ~10/s (throttle keeps the PEAK of each 100 ms so a clap is not averaged away). `value = energy/5000` clamped (same unverified scale as calibration), `threshold` = clap threshold on the same scale. Calibration frames keep `value`, now with `threshold:null, source:"calibration"`.
- `heard {stage, text, matched, ts}` for every non-empty recognised phrase (keyword stage incl. non-matching; modifier stage).
- `window {name, seconds_left}`: `keyword` (listener collects `modifier_window_seconds` of audio for the keyword - existing behaviour), `claps`, `modifier`, `idle`; at most 2 frames/s while counting, name changes always sent. `seconds_left: 0` = capture done, recogniser running.
- `mic {status, name, detail?}`: on connect (appended AFTER the original 4 snapshot frames) and on change. `simulated` = node started with `--simulate` (listener not running); `live` = listener running; `unavailable`/`error` from `Listener error: ...` status lines ("Invalid input device", "No module", ... = unavailable, others = error) and recovers on the next "Calibrated/Using saved threshold" line. `name` = "System default microphone", or the name from the last `list_mics`, else "Input device N".
- Wiring: `Node.listener_hooks` (filled by `UiBridge.start`) is passed to the Listener `Node.run` builds; the bridge's own `start` command passes the same hooks. `Node.simulate` is set by `main`/`run`. Without `--ui-port` nothing is registered.

### What the UI sees while the recogniser works (no second stream is ever opened)
The default recogniser (`google_recognizer`) works on frames already read; it does not open an audio source. While it runs (network, up to a few seconds) the Listener is not reading, so **no `level` frames arrive**; `window keyword seconds_left 0` is sent just before. The UI shows "Recognising speech..." and, after 1.5 s without a level, empties the bar ("Waiting for audio"). Likewise during a countdown (listener only drains the mic) there are no level frames. If a different recogniser opened its own device the same gap would occur; no code here reads the mic outside the Listener. Mic status is NOT live-probed (that would need a second PyAudio handle).
In `--simulate` there is no Listener: no level/heard/window frames, only the `simulated` mic frame.

## UI (device/ only)
Home: mic chip (live / simulated (no mic) / unavailable / error + one-line help), `role="meter"` level bar with `aria-valuenow`/`aria-valuetext`, clap-threshold tick, "Hearing sound" / "Quiet" (level >= half the clap threshold, or 0.04 without one), window label with seconds left, clap dots (● ○, newest flashes), "Heard "..." matched / not matched" strip fading after 6 s. Heard phrases also go to the timeline ("Heard "x" - not the keyword"). `prefers-reduced-motion`: no transition/flash. CANCEL, countdown, keyboard shortcuts untouched (LiveFeedback sends nothing). Colours only via tokens (amber for clap dots, clay for bad mic).
Reducer: `levelMeta`, `heard`, `window`, `mic` (+ `_at` local receive time for staleness/fade). Old frames (`level` with only `value`) still reduce. Helpers in `src/lib/feedback.js`.
Mock: emits `mic` (MOCK_MIC=live|simulated|unavailable|error), `level` ~10/s with clap bursts, `window`, `heard` (one unmatched phrase, then the keyword, then the modifier).

## Windows real mic
`scripts/mic_check.py` (stdlib + pyaudio; message if pyaudio missing, device list with indices and default marker, 5 s live bar, diagnostics). Step-by-step run + troubleshooting added to `device/README.md` and `docs/HARDWARE_TRACK.md`.

## Verified (automated, fakes only)
- `python -m unittest discover -s tests -p "test_*.py"`: see PR. New: `tests/test_live_feedback.py` (level throttle + peak, clamp/threshold, heard matched/unmatched/junk, REAL Listener with fake stream/recogniser reporting an unmatched phrase and a matched keyword with the keyword->claps->idle window order, window dedup, mic simulated/unavailable/live/error/recovered/name/start-stop, calibration level shape, old frame shapes, hooks registered), `tests/test_mic_check.py`. Two existing tests updated for the extra appended `mic` snapshot frame.
- `python scripts/ui_bridge_smoke.py --fake-listener`: real Listener + fake mic/recogniser + real websocket: 15/15 (rate ~10/s, bursts visible, unmatched + matched + modifier phrases, windows, countdown reached, CANCEL works). Frames recorded into `device/test/fixtures/live_frames.jsonl` and replayed in `bridge_frames.test.js`.
- `ruff check --select E9,F63,F7,F82` clean; device (scratch copy, Node 20): lint, build, `npm test`, `npm run check:mock`.

## NOT verified
- **A real microphone**: the 5000 scaling, whether speech/ambient levels land sensibly against the "Hearing sound" rule (half the clap threshold is a guess), and that `mic_check.py` opens a real device on Windows (only the no-pyaudio path and helper maths were run).
- **Real speech recognition** (Google needs internet; never called here) and the real latency of the recognising gap.
- **Browser rendering**: the new components only compile/lint/build; layout, contrast, the flash animation, reduced-motion behaviour and the 6 s fade were not seen on screen. No component render tests.
- `mic` status heuristics rest on PyAudio/OS error text ("Invalid input device", ...); other Windows messages will show as `error`, not `unavailable`.
- Windows `pip install pyaudio` wheel availability per Python version is stated from general knowledge, not tested.
