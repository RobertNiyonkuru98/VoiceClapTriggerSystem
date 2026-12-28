# Work log: safety loop, device half (feat/safety-loop-device)

## What
- HELP button: engine `inject_button()` (keyword `button`, 0 claps, category `danger`), same countdown, cancel,
  dispatch and spool path. Bridge `button`, on-screen button, key H, `pi.node --help-pin` (off by default).
- Honest wording: the "help is on the way" claim at trigger time is gone from `pi/node.py` and `gui/app.py`.
  Spoken lines are in `mteas/messages.py`, screen lines in `device/src/lib/alertText.js`.
- `mteas/followup.py`: follows the latest alert, polls `GET /api/devices/alerts/{id}` every 3 s for up to
  15 min, handles false alarm. A later spool delivery is followed too (the client now reports the event id).
- `BackendClient`: `alert_status`, `false_alarm`, and observer hooks `on_delivered` / `on_rejected`.
  Retry and spool rules are unchanged.
- Listener: waits while the device is speaking and drops a keyword window it spoke into.
- Device screen: alert card (icon + words), false-alarm button with confirm, HELP at the top of Home.

## Deviations from the brief
- Extra alert status `failed`: the server refused the alert for good (400/422) or it could not be saved.
  Saying "saved, we keep trying" would be false there.
- Spoken and screen lines are in two modules (Python and JS), not one.
- A server status of `cancelled` for a delivered alert is shown as "This alert is closed."
- `npm test` script changed to `node --test test/*.test.js` (Node 24 rejects the bare folder).

## Verified
- `python -m unittest discover -s tests`: 138 run, OK, 2 skipped (temp venv, no PyAudio/PyQt).
- `ruff check --select E9,F63,F7,F82`: clean.
- `device/`: `npm ci`, lint, build, `npm test` (33), `npm run check:mock`.
- Browser, against the mock engine: HELP, countdown, sent, escalated, accepted, false alarm with confirm,
  key H then Esc.

## Not verified
- A real speaker and microphone (including the own-voice guard), a real Pi and GPIO buttons.
- The real backend half: tested only against a loopback fake of the contract.
- `gui/app.py` changes (PyQt not installed here).

## Known limits
- Only the most recent alert is followed and shown.
- A queued (not yet delivered) alert cannot be marked as a false alarm; it will still be sent.
- The own-voice guard covers the keyword window, not an announcement during the clap or category window.
- Alert following is not restored after a restart, except for alerts still in the spool.
