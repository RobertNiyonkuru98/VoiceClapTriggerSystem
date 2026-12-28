# UI rebuild plan: road signs

The system is in `docs/UI-SYSTEM.md`. Each step below is one small PR into `dev`, in order.

## For every PR

- Lint, build and tests pass for the app touched.
- Before and after screenshots at the real screen size (device about 390 px wide, desk 1280 px).
- `node scripts/check-contrast.mjs` passes; `node scripts/audit-colors.mjs` count goes down.
- No change to alert behaviour unless the step says so.

## Part 1: home device

| PR | Screen or part | What changes |
|---|---|---|
| 1 | Foundation | `device/src/main.jsx` imports `design/tokens.css`; map the old `--color-*` names to `--mt-*` for now; remove the Google Fonts import from `device/src/tokens.css`. Check the kiosk build works offline. Vite may need `server.fs.allow` to read `../design`. |
| 2 | Shared parts | New `ServiceSign`, `StatePanel`, `StepRow`, `Button` components, with tests. |
| 3 | Idle home (`Home.jsx`) | Household and link bar, blue Ready panel, HELP button. Not-listening and unreachable (`Unreachable.jsx`) states. |
| 4 | Three service buttons | See below. |
| 5 | Countdown | Red STOP band and big number; STOP replaces CANCEL as the word; Esc and Space still work; guard against double tap stays. |
| 6 | After sending (`AlertStatus.jsx`, `Timeline.jsx`) | Every state in the table; step rows; False alarm with its confirm step. "Hear again" only once the engine can repeat a line. |
| 7 | Listening feedback (`LiveFeedback.jsx`, `Ring.jsx`) | Clap dots, choose-service screen with the three signs. |
| 8 | Sounds and voice | Sound patterns per state in the engine (`pi/`, `mteas/voice.py`). |
| 9 | Setup (`Wizard.jsx`, `Settings.jsx`) and night theme | Restyle; decide when night turns on (a setting first). |

### PR 4: one touch for police, health or fire

The backend already routes `police`, `health` and `fire` to the matching responders
(`CATEGORY_ROLES` in `backend/routes/ws.py`), so no backend change is needed.

1. Screen: three service tiles above HELP. `device/src/lib/protocol.js`:
   `button: (service) => ({ type: 'button', service })`.
2. Bridge (`pi/ui_server.py`, `pi/node.py`): pass `service` on; accept only `police`, `health`,
   `fire`. Anything else is treated as no service.
3. Engine: `inject_button(category=None)` in `mteas/emergency_system.py`; no category keeps today's
   `danger`, so HELP and physical buttons behave as now.
4. Same countdown and the same STOP or cancel path as HELP. No shortcut that skips it.
5. While a countdown runs, the tiles are hidden and a second press does nothing (as today).
6. The countdown and after-sending screens show the chosen sign, and the voice names the service.
7. Tests: each service reaches the dispatch payload; an unknown value falls back; cancel sends
   nothing but the cancellation record; update `device/mock/server.mjs`.

**Countdown length.** The design says 8 seconds. The code's default is 10
(`mteas/configuration.py`) and each household can change it. The buttons use whatever HELP uses.
Changing the default to 8 is its own small decision and PR.

## Part 2: responder and admin web app

| PR | Screen | What changes |
|---|---|---|
| 10 | Foundation | `frontend/src/main.jsx` imports `design/tokens.css`; map old names; remove the Google Fonts import from `index.css`. Check the Vercel build can read `../design`. |
| 11 | Shared parts | Service sign, state tag, button, table, toast, pagination. |
| 12 | Live feed queue (`LiveFeed.jsx`, `cad.css`) | Dark top bar with counts and connection; queue table with state tags; empty, loading, error and connection-lost states. |
| 13 | Incident panel (`cadParts.jsx`) | Yellow incident bar with Accept, Call, Route, False alarm; person, timeline, map with the home marked. |
| 14 | Alarm and notices | Waiting and escalated sounds per the table; keep "alarm stops when nothing is waiting". |
| 15 | History and profile | `IncidentHistory.jsx`, `ResponderProfile.jsx`, `ResponderLayout.jsx`. |
| 16 | Sign in and sign up | `Login.jsx`, `Signup.jsx`, `HouseholdSignup.jsx`. |
| 17 | Admin | `AdminLayout`, `Overview`, `AlertLogs`, `Households`, `SystemLogs`, `Settings`. Not mocked yet: mock first, denser tables. |

## Part 3: finish

| PR | What |
|---|---|
| 18 | Desktop app (`gui/theme.py`): use the same colours, or retire it if the web device screen replaces it. |
| 19 | Remove the old E-Vuze token names; add `check-contrast.mjs` and `audit-colors.mjs --strict` to CI. |

## Open questions for the owner

- Should touching a service tile send that service, as assumed here?
- 8 or 10 seconds as the default countdown?
- Who checks the Kinyarwanda and records or approves the voice lines?
