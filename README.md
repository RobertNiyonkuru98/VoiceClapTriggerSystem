# MTEAS : Multi-Trigger Emergency Assistance System

A layered-verification emergency assistance prototype that connects three actors via voice, web, and real-time alerts.

| Actor | Interface | Technology |
|---|---|---|
| Household User | Desktop GUI (always-on mic) | Python + PyQt6 |
| Emergency Responder | Web browser : CAD terminal | React + FastAPI WebSocket |
| System Administrator | Web browser : admin dashboard | React + FastAPI REST |

---

## Architecture

```
[PyQt6 Desktop App]  →  POST /api/dispatch  →  [FastAPI Backend]  →  WebSocket push
       ↑                                              ↓
  Mic / TTS                                    PostgreSQL DB
  Keyword → Claps                                    ↓
  → Modifier → Countdown                   [React SPA : Vercel]
                                        /responder  /admin
```

The household device is always listening. When the user speaks a keyword, claps the required number of times, and optionally says a modifier word (fire / health / danger), a countdown starts before the alert fires. The backend saves the event and instantly pushes it over WebSocket to every logged-in responder of the matching role.

---

## For the Demo Facilitator

> **You do not need Python, Node.js, or any development tools.** Follow only these steps.

### Step 1 : Download the desktop app

1. Go to the **[Releases](../../releases)** tab of this GitHub repository.
2. Under the latest release, download **`MTEAS.exe`**.
3. Double-click `MTEAS.exe` to launch — no installation required.

The app is pre-configured to connect to the live backend (`https://mteas-backend.onrender.com`).

### Step 2 : Enter your device token

1. In the app, open the **Settings** tab.
2. Paste your **Device Token** into the "Device Token" field.
   - A token is generated at: `https://voice-clap-trigger-system.vercel.app/signup/household`
   - If a token was already prepared for the demo, it will be provided to you separately.
3. Click **Save profile**.

### Step 3 : Start listening

Switch to the **Dashboard** tab and click **Start Listening**. The mic is now active.

### Step 4 : Open the web dashboard

In a browser, go to `https://voice-clap-trigger-system.vercel.app` and log in with the credentials below:

| Dashboard | Username | Password |
|---|---|---|
| Responder (Health) | `responder_health` | `health123` |
| Responder (Fire) | `responder_fire` | `fire123` |
| Responder (Police) | `responder_police` | `police123` |
| System Administrator | `admin` | `admin123` |

---

## Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | 3.11+ | `python --version` |
| Node.js | 18+ | `node --version` |
| PostgreSQL | 14+ | Running locally or remote |
| Git | any | To clone the repo |

Windows users: install [PyAudio](https://pypi.org/project/PyAudio/) via a pre-built wheel if `pip install pyaudio` fails : see [this guide](https://stackoverflow.com/questions/52283840).

---

## Local Setup

### 1. Clone the repository

```bash
git clone <repo-url>
cd VoiceClapTriggerSystem
```

### 2. PostgreSQL : create the database

```sql
-- Run in psql or pgAdmin
CREATE DATABASE mteas;
```

### 3. Python environment

```bash
# Create and activate a virtual environment
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# Install everything : backend + desktop app
pip install -r requirements-gui.txt

# Offline speech model for the desktop app and device node (about 40 MB, once)
python scripts/get_speech_model.py
```

Speech is recognised on your machine (Vosk); no audio is sent anywhere. Without the model, voice triggers are
off and say so. The online `google` engine is used only if you choose it in Settings.

**Recorded voice (optional).** The device can play recordings made by a person instead of computer speech.
Put one WAV file (16-bit PCM) per line in `voices/<language>/`, for example `voices/rw/sending.wav`;
`python scripts/missing_voice_files.py rw` lists the file names, the English lines and what is still missing.
Choose the language in Settings (desktop app), with `--voice-language rw` or `MTEAS_VOICE_LANGUAGE` (device
node), or as `voice_language` in `mteas_config.json`. A line without a recording is read by the computer.
Linux needs `aplay` (package `alsa-utils`). `voices/` is git-ignored.

### 4. Backend : environment variables

Create a `.env` file in the **project root** (next to `requirements.txt`):

```env
DATABASE_URL=postgresql+asyncpg://<user>:<password>@localhost/mteas
MTEAS_JWT_SECRET=any-long-random-string-you-choose
```

Replace `<user>` and `<password>` with your local PostgreSQL credentials.

### 5. Start the backend

```bash
# From the project root, with the .venv active
uvicorn backend.main:app --reload
```

The backend starts on **http://localhost:8000**.  
On first run it automatically creates all tables and seeds the default accounts (see [Test Accounts](#test-accounts)).

Swagger UI (interactive API docs): http://localhost:8000/docs

### 6. Frontend : React SPA

```bash
cd frontend
npm install
npm run dev
```

The React SPA starts on **http://localhost:5173**.

- Admin dashboard: http://localhost:5173/admin
- Responder CAD terminal: http://localhost:5173/responder

> The `frontend/.env` file is already set to point at `http://localhost:8000`, so no extra config is needed for local dev.

### 7. PyQt6 Desktop App (Household User)

**Recommended (no Python needed):** Download `MTEAS.exe` from the [GitHub Releases](../../releases) page and double-click it. The app already points at the deployed backend — skip to step 4 below.

**Alternative (run from source):**

```bash
# From the project root, with the .venv active
python -m gui.app
```

On first launch:

1. Go to the **Settings** tab.
2. **Dispatch channel** is pre-set to `backend`.
3. **Backend API URL** is pre-set to `https://mteas-backend.onrender.com`.
4. Paste a **Device Token** generated from the Household Signup page (`https://voice-clap-trigger-system.vercel.app/signup/household`).
5. Click **Save profile**.
6. Switch to the **Dashboard** tab and click **Start Listening**.

---

## Test Accounts

These are seeded automatically on the first backend startup **when `ENV` is not `production`**. In production only `admin` is seeded (see `MTEAS_ADMIN_PASSWORD` / `MTEAS_SEED_DEMO` below):

| Username | Password | Role |
|---|---|---|
| `admin` | `admin123` | System Administrator |
| `responder_health` | `health123` | Health / Medical Responder |
| `responder_fire` | `fire123` | Fire Responder |
| `responder_police` | `police123` | Police / Security Responder |

A seed household is also created: **"Test Home (Rwanda)"** : device token `dev_kigali_123` : pre-loaded into `mteas_config.json` if you want to skip the signup flow.

---

## Demo Flow

1. **Start** the backend (`uvicorn`) and frontend (`npm run dev`).
2. Open http://localhost:5173 in a browser, log in as **`responder_fire`** / `fire123`.
3. The Responder CAD terminal shows a live WebSocket badge (green dot).
4. In a second tab, log in as **`admin`** / `admin123` : see the overview map.
5. Launch `python -m gui.app`.
6. On the Dashboard, click **Start Listening** : the mic starts monitoring.
7. Say the keyword (default: *"jesus"*), clap twice, say *"fire"* : then let the countdown complete.
   - Or use the **Developer / Test** panel to inject steps without a mic.
8. Watch the Responder console receive the alert with an audible alarm, map pin, and address.
9. Acknowledge → complete the SOP checklist (En Route → On Scene → Scene Secured) → Resolve.
10. The Admin Overview map updates and the event moves to history.

---

## Environment Variables Reference

### Backend (root `.env`)

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Yes | PostgreSQL connection string (`postgresql+asyncpg://...`). Required when `ENV=production` (the app refuses to start without it); in development it falls back to a passwordless local `postgres@localhost/mteas`, so put your real URL in `.env` |
| `MTEAS_JWT_SECRET` | Yes | Secret key for signing JWT tokens |
| `ENV` | No | `development` (default) or `production`. In production the backend refuses to start without `MTEAS_JWT_SECRET` |
| `MTEAS_CORS_ORIGINS` | No | Comma-separated extra browser origins allowed by CORS (the Vercel domain and, outside production, `localhost:5173` are always allowed) |
| `MTEAS_ALLOW_UNREGISTERED_DEVICES` | No | Dev only. `1` lets `/api/dispatch` accept unknown device tokens (e.g. the GUI inject path sending `local`). Default: rejected with 401 |
| `MTEAS_ADMIN_PASSWORD` | No | Production only. Password for the seeded `admin` user. If unset, a random one is generated and printed once in the log |
| `MTEAS_SEED_DEMO` | No | Production only. `1` also seeds the demo responder accounts and demo household |
| `MTEAS_LOG_RETENTION` | No | Max rows kept in the persistent `system_logs` table behind Admin > System Logs; oldest are pruned (default `5000`) |
| `MTEAS_DEVICE_ONLINE_SECONDS` | No | Seconds since a device's last heartbeat/dispatch before the admin console shows it Offline (default `180`) |
| `MTEAS_OPEN_HOUSEHOLD_SIGNUP` | No | `1` lets anyone (unauthenticated) register households via `POST /api/auth/signup/household` even when `ENV=production`. Default in production: admin login required (401/403 otherwise). Outside production signup is always open |
| `MTEAS_TRUSTED_PROXY_HOPS` | No | Number of trusted reverse proxies in front of the backend, for rate-limiting by client IP: the Nth entry from the right of `X-Forwarded-For` is used. Default `1` (Render); `0` ignores the header and uses the socket peer |

### Device endpoints (token-authenticated)

| Route | Auth | Purpose |
|---|---|---|
| `POST /api/devices/heartbeat` `{"device_id": "<token>"}` | device token in body | Keep-alive; **writes** `last_seen`. 401 on unknown token |
| `GET /api/devices/me` | header `X-Device-Token: <token>` | Read-only identity check used by the device UI. Returns `{household_name, owner_name, status, last_seen}` (no token, address or phone). Does **not** update `last_seen`. 401 on unknown/missing token. Rate limit `MTEAS_RL_DEVICE_ME` (default 60/min). `household_name` currently equals `owner_name` (a household has no separate display name) |
| `GET /api/devices/alerts/{id}` | header `X-Device-Token` | Own household's alert: `{id, status, category, responder_unit, accepted_at, escalated}`; status is `sent`, `accepted`, `resolved`, `cancelled` or `false_alarm`. 404 for anyone else's. Read-only (no `last_seen`). `MTEAS_RL_DEVICE_ALERT` (default 120/min) |
| `POST /api/devices/alerts/{id}/false-alarm` | header `X-Device-Token` | Resident withdraws an alert that is unacknowledged or acknowledged (409 otherwise). `MTEAS_RL_FALSE_ALARM` (default 30/min). An alert not acknowledged within `MTEAS_ESCALATE_SECONDS` (default 60) is marked escalated for responders; nothing else is dispatched |

### Frontend (`frontend/.env` or Vercel dashboard)

| Variable | Default | Description |
|---|---|---|
| `VITE_API_URL` | `http://localhost:8000` | Base URL for all REST API calls |
| `VITE_WS_URL` | `ws://localhost:8000` | Base URL for WebSocket connection |

---

## Project Structure

```
VoiceClapTriggerSystem/
├── backend/                  FastAPI backend
│   ├── main.py               Entry point : routes, CORS, lifespan
│   ├── auth.py               JWT helpers
│   ├── database.py           SQLAlchemy models + seed data
│   └── routes/
│       ├── auth.py           Login, signup (responder + household)
│       ├── dispatch.py       POST /api/dispatch : receives PyQt events
│       ├── events.py         Event log + stats + status updates
│       ├── admin.py          Admin-only user/household/config routes
│       └── ws.py             WebSocket hub
├── frontend/                 React + Vite SPA
│   ├── src/
│   │   ├── App.jsx           Router + auth context
│   │   ├── pages/
│   │   │   ├── admin/        Admin dashboard pages
│   │   │   └── responder/    Responder CAD terminal pages
│   │   └── components/
│   │       └── BaseMap.jsx   Leaflet map with pins, triangulation, heatmap
│   ├── .env                  Local dev env vars
│   └── vercel.json           SPA routing config for Vercel
├── gui/
│   └── app.py                PyQt6 desktop app (Household User)
├── mteas/                    Core engine (keyword, claps, dispatch, state machine)
├── tests/                    Unit + integration tests
├── docs/
│   ├── SRS_ADDENDUM.md       Multi-actor SRS extension (FR 7–9)
│   └── DESIGN_DECISIONS.md   Logged architecture decisions
├── render.yaml               Render deployment blueprint
├── requirements.txt          Backend-only deps (what Render installs)
├── requirements-gui.txt      Full local deps : backend + desktop app
└── .env                      Local backend secrets (not committed)
```

---

## Database Migrations (Alembic)

The backend applies pending migrations automatically on startup, so deploys need no extra step.
Existing databases (created before Alembic) are upgraded in place and keep their data.

To change the schema, edit the models in `backend/database.py`, then:

```bash
# from the project root, with the .venv active and DATABASE_URL pointing at a dev database
alembic revision --autogenerate -m "describe the change"   # review the generated file!
alembic upgrade head                                       # or just restart the backend
alembic check                                              # exits non-zero if models and migrations differ
```

The test suite fails if a model changes without a migration (`backend_tests/test_migrations.py`).

---

## Running Tests

```bash
# Python unit tests
python -m unittest discover -s tests -p "test_*.py"

# Headless engine demo (no mic required)
python -m mteas.sim_demo
```

## Pre-commit hooks

```bash
pip install pre-commit
pre-commit install        # runs on every commit
pre-commit run --all-files
```

Checks for merge-conflict markers, large files, private keys, serious Python errors
(the same ruff rules as CI) and blocks `.pyc`, `.log` and `.env` files.
