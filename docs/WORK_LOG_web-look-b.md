# Work log: web app in "road signs" (branch feat/web-look-b)

## What changed
- `frontend/` uses `design/tokens.css`, the Overpass font and `design/icons/`. The old E-Vuze
  tokens and the Google Fonts import are gone; no colour is hard-coded in `frontend/src`.
- Responder desk: ink top bar, queue table (State, Where, Who, How, Open for), incident bar
  (yellow waiting, red escalated) with Accept, Directions and False alarm, then person, timeline
  and map with the home marked. History and profile restyled.
- Admin: all pages restyled; tables stack into cards on phones. New read-only **Live now** page
  (`/admin/live`): waiting and escalated alerts, live over the same socket, no alarm, no Accept.
- Sign in, sign up and household registration restyled. Fields now have linked labels.
- Map markers are the service signs or a home diamond; the chart uses fill patterns, not colour.
- **Unsorted alerts:** an alert with no category (null or `general`) is now shown to, rings for,
  and can be accepted from every responder desk, labelled "Unsorted".

## Still needed from the backend for unsorted alerts
- `backend/routes/dispatch.py` sends an alert with no category to `roles=[]`, so only admins get
  it live. Responder desks see it on load or reconnect until that changes.
- `backend/routes/events.py` refuses a responder's Accept for it (403). Fixed separately.

## Visible words and names that changed (for browser tests)
- Queue rows: tags "Waiting", "Escalated", "Yours" or the unit name (shown in capitals by CSS).
  "Not accepted" and "Accepted by you/<unit>" remain in the incident bar, not in the rows.
- "Medical" is now "Health" (category word, "Health Unit", "Health Services", log filter and
  chart legend, which was "Healthcare"). "Police / Danger" in the legend is "Police".
- "General" is now "Unsorted".
- The "Alert details" heading is replaced by "Person" and "Heard". "Queue (n)" is kept for screen
  readers only. Sign-in and sign-up titles are now level-1 headings.
- Pagination shows "Previous" (name stays "Previous page"). Household Edit and Delete show words
  (names unchanged). Dialog close buttons are named "Close". The token copy button says "Copy".
- Danger Zone results no longer start with an emoji.
- New admin link: "Live now". Button names on the desk are unchanged.

## Not built
- New sounds (waiting and escalated still use the same looping alarm).
- Kinyarwanda. A Call button in the incident bar (Call stays beside the number).

## Deploy note
The build reads `../design`. On Vercel, "Include source files outside of the Root Directory" must
stay on (the default).

## Checks (2026-12-28)
- `npm run lint`: two `exhaustive-deps` warnings (AlertLogs, LiveFeed effects), no errors.
- `npm run build`: pass (Vite warns the JS chunk is over 500 kB).
- `check-contrast.mjs`: all pairs pass. `audit-colors.mjs`: nothing left in `frontend/`.
- Mocked API and socket, headless Chromium: 63 screenshots at 1440x900, 1024x768 and 390x844
  (vault, `PROJECTS/MTEAS-Design/web-built/`), axe clean, no horizontal overflow.
- Behaviour, same mocks: alarm on new and loaded alerts, stops on accept here or elsewhere,
  mute, escalation banner, answers from the device, 409 on accept, J/K/arrows/A/Escape, both
  confirmations, reconnect, unsorted alerts for all three roles, admin Live now. All pass.
- Not tested: a real backend, real audio by ear, desktop notifications, real users.
