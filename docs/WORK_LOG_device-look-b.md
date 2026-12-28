# Work log: home device in "road signs" (branch feat/device-look-b)

## What changed
- `device/` uses `design/tokens.css`, the Overpass font and `design/icons/`. The old device tokens
  and the Google Fonts import are gone; the build works offline.
- Three one-touch buttons (Police, Health, Fire) above HELP, with the same cancellable countdown.
  `inject_button(service)` in the engine; `service` on the `button`, `state` and `alert` frames.
  No service (HELP, key H, GPIO button) still sends `danger`. No backend change.
- Countdown: big number and a red STOP button. STOP replaces CANCEL. Countdown length and saved
  settings are unchanged.
- State panels and step rows after sending; side by side layout from 820 px wide.
- "Help is coming" is a hollow ring with a tick, not an octagon (icon file and UI-SYSTEM updated).

## Behaviour that differs from before
- The idle CANCEL button is gone: outside a countdown the engine ignored it.
- "Ready" shows only while the microphone can hear; otherwise "Not listening".
- A countdown brings the screen back to Home from Timeline or Settings.
- Service tiles are hidden while a question is open, so an answer is not mistaken for a new call.
- "Stop listening" is hidden during a countdown.
- A voice-chosen "police" (category `danger`) shows the police sign.

## Not built
- Sounds per state, "Hear again", the night theme switch, Kinyarwanda.
- Step rows have no times: the engine does not send them.

## Checks (2026-12-28)
- `python -m unittest discover -s tests`: 178 tests OK, 2 skipped.
- CI's `ruff check backend mteas --select E9,F63,F7,F82`: pass.
- device `npm run lint`, `npm test`, `npm run build`, `npm run check:mock`: pass.
- `check-contrast.mjs`: all pairs pass. `audit-colors.mjs`: nothing left in `device/`.
- Every state screenshotted at 1024x600, 390x844 and 1440x900 (vault,
  `PROJECTS/MTEAS-Design/device-built/`), axe clean.
- On a phone-width screen, HELP and the tiles sit below an open alert card (scroll).
- Real engine (`pi.node --simulate --ui-port`) driven from the built screen: Fire tile and STOP,
  key H and Escape, double tap on a sign, Police tile to expiry with no backend.
- Not tested: real users, a real touchscreen or Pi, a microphone, spoken lines by ear.
