# MTEAS: Multi-Trigger Emergency Assistance System

A home emergency alert prototype for Rwanda. A household calls for help by **saying "help" and clapping**, or by
**pressing a button**. The home says aloud what is happening, and police, health or fire responders see the alert
on a web console. It is designed to be usable by people who do not read.

> **Prototype, not an emergency service.** No police, ambulance or fire service receives these alerts. In a real
> emergency in Rwanda call **112** (police) or **912** (ambulance).

## What it does

- **Three ways to ask for help:** voice word and claps, a HELP button, or Police / Health / Fire buttons, each with
  a countdown that can be stopped.
- **Talks back:** every step is shown and spoken. "Help is coming" appears only after a responder accepts.
- **People around the home:** household-chosen trusted people and approved community first responders are told at
  the same time (SMS is simulated).
- **Watch my home:** a door sensor warns, then alerts, while the household is asleep or away (simulated sensor).
- **When things fail:** another try after missed claps, practice mode, silent help, lost-internet and low-battery
  warnings, and a backup text (simulated).
- **Offline speech:** recognised on the device with Vosk. English only for now.

## Parts

| Part | Folder | What it is |
|---|---|---|
| Backend | `backend/` | FastAPI, PostgreSQL, live updates over WebSocket |
| Responder and admin web app | `frontend/` | React |
| Home device | `mteas/`, `pi/`, `device/` | Python engine and React screen; runs on a laptop today |
| Android home app | `mobile/` | Buttons, and voice and claps while the app is open |
| Windows desktop app | `desktop/` | The web console packaged with Tauri |
| Hardware experiments | `firmware/`, `hardware/` | ESP32 (builds, simulated in Wokwi) and Arduino (TinkerCAD) |

## How well is it tested?

- Automated unit, API, browser and Android emulator tests run on GitHub.
- Tried by hand: voice and claps reaching the police console, and the Android app on one phone.
- **Not tried:** a physical device or sensor, real SMS, Kinyarwanda, or any trial with households or responders.
- A distress-sound experiment caught 51% of distress clips and is **not** part of the product.

## Run it on your computer

You need Python 3.11+, Node.js 20+ and PostgreSQL 14+.

```bash
git clone https://github.com/RobertNiyonkuru98/VoiceClapTriggerSystem.git
cd VoiceClapTriggerSystem
python -m venv .venv
.venv\Scripts\activate                  # macOS / Linux: source .venv/bin/activate
pip install -r requirements-gui.txt
python scripts/get_speech_model.py      # offline speech model, about 40 MB, once
(cd frontend && npm install) && (cd device && npm install)
```

Create a database called `mteas`, then a `.env` file in the project root:

```env
DATABASE_URL=postgresql+asyncpg://<user>:<password>@localhost/mteas
MTEAS_JWT_SECRET=<a long random string>
```

On Windows one script starts everything and opens the two screens:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1
```

Stop with `scripts\stop-local.ps1`. To run the parts yourself:

```bash
uvicorn backend.main:app --reload       # http://localhost:8000 (API docs at /docs)
cd frontend && npm run dev              # http://localhost:5173
```

### Accounts

On a local, non-production database the backend creates demo accounts and a demo household (see
`_SEED_USERS` in `backend/database.py`). **They are for your own computer only.** Never use them on a server
others can reach.

With `ENV=production` only `admin` is created, with the password in `MTEAS_ADMIN_PASSWORD`. To change accounts
later: sign in as administrator, open **Settings**, create new accounts with strong passwords, then deactivate
the old ones.

## Guides

| Topic | File |
|---|---|
| Android app | [docs/ANDROID_APP.md](docs/ANDROID_APP.md) |
| Trusted people and community responders | [docs/PEOPLE_AROUND_HOME.md](docs/PEOPLE_AROUND_HOME.md) |
| Watch my home | [docs/WATCH_MODE.md](docs/WATCH_MODE.md) |
| Power and internet backup | [docs/POWER_AND_BACKUP.md](docs/POWER_AND_BACKUP.md) |
| Live listening | [docs/LIVE_LISTENING.md](docs/LIVE_LISTENING.md) |
| Data protection (draft, not legal advice) | [docs/DATA_PROTECTION_CHECK.md](docs/DATA_PROTECTION_CHECK.md) |
| Desktop app | [docs/DESKTOP_APP.md](docs/DESKTOP_APP.md) |
| Hardware and simulators | [docs/HARDWARE_TRACK.md](docs/HARDWARE_TRACK.md), [docs/WOKWI_GUIDE.md](docs/WOKWI_GUIDE.md), [hardware/tinkercad/GUIDE.md](hardware/tinkercad/GUIDE.md) |
| Requirements | [docs/SRS_ADDENDUM.md](docs/SRS_ADDENDUM.md) |
| Testing | [docs/TESTING.md](docs/TESTING.md) |
| Design | [docs/UI-SYSTEM.md](docs/UI-SYSTEM.md) |

## Settings

Backend (`.env`):

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string. Required in production |
| `MTEAS_JWT_SECRET` | Signs sign-in tokens. Required in production |
| `ENV` | `development` (default) or `production` |
| `MTEAS_CORS_ORIGINS` | Extra browser origins to allow, comma-separated |
| `MTEAS_ADMIN_PASSWORD` | Production: password of the first `admin` |
| `MTEAS_SEED_DEMO` | Production: `1` also creates the demo accounts. Do not set on a public server |
| `MTEAS_OPEN_HOUSEHOLD_SIGNUP` | Production: `1` lets anyone register a household |
| `MTEAS_ALLOW_UNREGISTERED_DEVICES` | Development only: accept unknown device codes |
| `MTEAS_ESCALATE_SECONDS` | Unaccepted alerts are marked escalated after this (default 60) |
| `MTEAS_DEVICE_ONLINE_SECONDS` | Silence before a device shows as offline (default 180) |
| `MTEAS_LOG_RETENTION` | Rows kept in the system log (default 5000) |
| `MTEAS_TRUSTED_PROXY_HOPS` | Reverse proxies in front of the backend, for rate limits (default 1) |

Web app: `VITE_API_URL` and `VITE_WS_URL` (default to `localhost:8000`).

A household's device code is its password. Do not publish or share it.

## Database changes

Migrations run when the backend starts. After editing models in `backend/database.py`:

```bash
alembic revision --autogenerate -m "describe the change"   # review the file
alembic check
```

## Tests

```bash
python -m unittest discover -s tests -p "test_*.py"
TEST_DATABASE_URL=postgresql+asyncpg://<user>@localhost/mteas_test pytest backend_tests   # wipes that database
cd device && npm test
```
