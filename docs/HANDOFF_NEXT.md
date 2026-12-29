# MTEAS handoff: where we are and what is next (updated 2026-12-28)

For whoever picks this up next, including the owner. Details of each change are in `docs/WORK_LOG_*.md`;
status by topic is in `docs/PROGRESS.md`.

## In one minute
MTEAS is a home emergency device plus web consoles. A spoken word and claps (or a button: Police, Health,
Fire, HELP) start a countdown (10 s by default, STOP cancels). The alert goes to a FastAPI + PostgreSQL
backend and rings on the responder console (React). The home is told only what is true: received, no answer
yet, accepted. The owner runs this as a self-project; the course is submitted.

## Start it (Windows, PowerShell, project folder)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -LocalApi
powershell -ExecutionPolicy Bypass -File scripts\stop-local.ps1
```
Four labelled windows (backend, web app, device engine, device screen) and two browser pages. The script
says what is missing and how to fix it. `-CheckOnly` checks without starting, `-Simulate` runs without the
microphone, `-NoBrowser` opens no pages. It refuses a database that is not on this computer unless
`-AllowRemoteDb`, because starting the backend applies migrations to it.

By hand, one window each (`.venv` active):
1. `uvicorn backend.main:app --reload`
2. `cd frontend; npm run dev` (http://localhost:5173)
3. `python -m pi.node --no-gpio --ui-port 8770 --backend-url http://localhost:8000 --device-token dev_kigali_123`
4. `cd device; npm run dev` (http://127.0.0.1:5174)

First time only: `python -m venv .venv`, `pip install -r requirements.txt -r requirements-pi.txt`,
`python scripts/get_speech_model.py`, `npm install` in `device/` and `frontend/`, a PostgreSQL database
`mteas`, and `.env` (see README). Logins are in README "Test Accounts".

**To test by hand:** `MTEAS-Test-Checklist.md` in the owner's vault (`PROJECTS/`).

## Branches and production
- `dev` is where work lands (pull requests). `main` is production; release = pull request from `dev` to
  `main`, approved by the owner. Never push to either directly.
- `main` is at `85361c2`, 57 commits behind `dev` (at `13eaef9`, before the start script).
- On 2026-12-28 the live backend (`https://mteas-backend.onrender.com`) reported commit `d79bf95`: `main`
  without its last (trigger) commit. The last `deploy-check` run failed waiting for the new version. Look at
  Render's deploy log and auto-deploy setting before relying on a release.
- So nothing from PR #31 onwards is live: safety loop, buttons, questions, quiet mode, offline speech, new
  look, live listening, watch my home.

## What is built (all in `dev`, PRs #31-#51)
Safety loop (status, false alarm, escalation after 60 s), HELP and three service buttons, two questions and
quiet mode, offline speech (Vosk), road-sign look on device and web, admin "Live now", server-side limit on
which alerts a responder can read, recorded voice playback (no recordings yet), Windows desktop app for
responders and admin (built by GitHub Actions), one-way live listening (off unless the household turns it on).

Watch my home (`docs/WATCH_MODE.md`): door watch while asleep or away, tried with a simulated door only.
The reed switch wiring has not been tried on a Pi.

## Checked, and not checked
Last CI run on `dev` (2026-12-28, after #51): 216 engine tests (2 skipped), 147 backend, 47 device,
11 browser tests, firmware C checks, all green. The start and stop scripts were run on the owner's PC with
Windows PowerShell 5.1, a throwaway database and `-Simulate`.

**Confirmed by the owner:** HELP, police accept, the device speaks and updates.

**Not tested:**
- The real voice flow: "jesus", claps, "police" through a real microphone. A clap bug on Windows (speech
  output hanging) was fixed in #40 and has not been confirmed since.
- Spoken answers, the guard against hearing its own voice, live listening with real sound.
- The desktop installer by a person, and against a real backend.
- Raspberry Pi, GPIO buttons, kiosk scripts, TinkerCAD circuits, ESP32 (never built with ESP-IDF).
- Real phones, touchscreen, screen readers, real users, long runs.
- Production mode and everything on the live site.

## Release blockers (before any `dev` to `main` release)
1. **Data-protection check for live listening** (`docs/LIVE_LISTENING.md`), or take it out of the release.
2. **Demo passwords.** README publishes them. Change the responder and admin passwords on the live system.
3. **Real voice flow confirmed** with a microphone.
4. **Render deploys `main`** (see "Branches and production").

Also check at release time: migrations up to `0005` run when the backend starts (back up first);
`render.yaml` still names the database `mteas-db` while the real one is `mteasdb` (rename before any
Blueprint re-sync); Vercel must keep "include files outside the root directory" on (the web app reads
`design/`) and have `VITE_API_URL` / `VITE_WS_URL`; the desktop app needs the new backend
(origin `http://tauri.localhost`).

## Waiting on the owner
- Run the checklist, above all the voice steps.
- Keep or remove live listening.
- A Kinyarwanda speaker to record the lines (`python scripts/missing_voice_files.py rw`).
- Correct the user stories and activation rules drafts.
- Branch protection (neither branch is protected; CI jobs: backend, frontend, device, e2e, firmware).
- The old database password is in git history (commit `cc04284`): rotate it if it is used anywhere.

## Known gaps
- Screens and spoken lines are English only.
- A responder desk on a phone needs a scroll to "Accept incident".
- "A Fire responder accepted" can show while police, who own the incident, have not accepted.
- Not built: talk-back, distress-sound detection, real SMS (trusted people get a simulated one, see
  `docs/PEOPLE_AROUND_HOME.md`), Android app, battery, PCB.
- Parts of `docs/SRS_ADDENDUM.md` "What is not built" are out of date (recorded-voice playback and the
  desktop installer now exist).

## How to work on this
- Feature branch from `origin/dev`, pull request into `dev`. No AI co-author line or "Generated with" footer.
- Never paste or print secrets. Never run Danger Zone actions on the live database.
- Work in a clone under `~/` in WSL (`/mnt/c` is very slow, and the Windows `node_modules` do not run in Linux).
  Check free memory before heavy steps.
- After a merge: `ruff check backend mteas --select E9,F63,F7,F82`,
  `python -m unittest discover -s tests`, `pytest backend_tests -q`, `npm test` in `device/`, then CI.
- Read for decisions: `docs/DESIGN_DECISIONS.md`, `docs/UI-SYSTEM.md`, `docs/SRS_ADDENDUM.md`,
  `docs/HARDWARE_TRACK.md`. Design tokens are in `design/tokens.css`.
