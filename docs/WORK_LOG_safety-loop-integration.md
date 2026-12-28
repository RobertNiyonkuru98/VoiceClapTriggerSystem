# Work log: safety loop, integration trial (fix/safety-loop-integration)

## What
`feat/safety-loop-backend` (#32) and `feat/safety-loop-device` (#31) merged locally (no conflicts) and run
together: real backend on a throwaway Postgres 16, real `python -m pi.node --simulate --no-gpio`, driven over
the UI bridge, responders over REST and the responder WebSocket. No mismatch was found and no product code changed.

This branch adds only `scripts/safety_loop_smoke.py` and this log. **Merge it after #31 and #32.**

## Run it
    python scripts/safety_loop_smoke.py --backend-python <venv>/bin/python --device-python <venv>/bin/python
The interpreter running the script needs `websockets`. It also needs the Postgres server binaries (`--pg-bin`)
and `node`. It uses only 127.0.0.1 and a temp directory, and stops what it started.

## Verified (two runs, all passed)
- Button: countdown, sent, police sees it (fire does not), escalation on device and responder, accept (unit
  Police), resolve.
- False alarm from the device and from a responder, each before and after acceptance.
- Cancel raises no alert; extra button presses during a countdown give one alert.
- Voice-simulated alerts (injected steps and `simulate`) reach the fire responder; accept (unit Fire), resolve.
- Spoken lines, alert screen lines and bridge messages claim help only for `accepted`.
- Merged tree: `python -m unittest discover -s tests` 138 OK (2 skipped); `device` tests 33 passed.

## Not verified / noted
- No browser: responder web pages and device screen layout were not rendered here.
- No microphone, speaker, GPIO, offline spool, or deployed backend. Backend pytest was not rerun (#31 does not
  touch backend code).
- Cancel still records a `cancelled` event on the backend (behaviour from before Phase 1). Responders are not
  alerted, but the device's "Nothing was sent." is loose wording.
- If an admin accepts, the device says "A Control room responder accepted."
