# Testing MTEAS

CI (`.github/workflows/ci.yml`) runs every layer on each pull request. All of it runs on your machine
only: never point a test at the deployed backend or a database you want to keep.

| Layer | What it covers | CI job |
|---|---|---|
| Python unit (`tests/`) | listener, clap counting, category words, node, spool, voice | `backend` |
| Backend API (`backend_tests/`) | routes, roles, routing of alerts, migrations | `backend` |
| Device screen (`device/test/`) | reducer and wording, mock server check, colour contrast | `device` |
| Responder web | lint and build | `frontend` |
| Firmware | clap logic in C | `firmware` |
| Safety loop (`scripts/safety_loop_smoke.py`) | real backend + real node, no browser | `e2e` |
| Browser (`e2e/`) | backend + node + both web apps in Chromium | `e2e` |

Needs Python 3.11+, Node 22+ and, for the database tests, Docker (or any local PostgreSQL 16).
Commands run from the repository root.

## Setup

PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt "websockets>=13" pytest httpx

docker run -d --name mteas-test-db -p 5432:5432 -e POSTGRES_USER=mteas -e POSTGRES_PASSWORD=mteas -e POSTGRES_DB=mteas_test postgres:16
docker exec mteas-test-db createdb -U mteas mteas_e2e
docker exec mteas-test-db createdb -U mteas mteas_smoke
```

Linux / macOS: the same, with `source .venv/bin/activate`.

## Unit and API tests

```powershell
python -m unittest discover -s tests -p "test_*.py"

$env:TEST_DATABASE_URL = "postgresql+asyncpg://mteas:mteas@127.0.0.1:5432/mteas_test"  # dropped and recreated
python -m pytest backend_tests -q
```

bash: `TEST_DATABASE_URL=... python -m pytest backend_tests -q`. Without the variable these tests are skipped.

## Device screen, responder web, firmware

```powershell
cd device
npm ci; npm run lint; npm test; npm run build; npm run check:mock
cd ..
node scripts/check-contrast.mjs
cd frontend
npm ci; npm run lint; npm run build
cd ..
make -C firmware test    # needs make and a C compiler (on Windows: WSL)
```

## Safety loop (about 3 minutes)

It wants an empty database, so recreate `mteas_smoke` before running it again.

```powershell
python scripts/safety_loop_smoke.py --database-url "postgresql+asyncpg://mteas:mteas@127.0.0.1:5432/mteas_smoke"
docker exec mteas-test-db dropdb -U mteas --force mteas_smoke
docker exec mteas-test-db createdb -U mteas mteas_smoke
```

On Linux with the PostgreSQL server installed, leave out `--database-url`: the script starts a
throwaway cluster itself (`--pg-bin`).

## Browser tests (about 1 minute)

Install `frontend` and `device` (`npm ci` in each) first, then:

```powershell
cd e2e
npm ci
npx playwright install chromium
$env:E2E_DATABASE_URL = "postgresql+asyncpg://mteas:mteas@127.0.0.1:5432/mteas_e2e"   # this is the default
npx playwright test
```

Run it with the virtual environment active, or set `E2E_PYTHON` to its `python`. The run starts and
stops everything itself on ports 8765, 8771, 4173 and 4174. It closes any open incident in its
database before each test.

After a failure: `npx playwright show-report` (screenshot and trace). In CI the same files and the
logs are in the `e2e-failure` artifact.

### What the browser tests look for

Elements are found by role and visible text, not by CSS class, so a restyle does not break them.
Changing one of these strings does:

- Device screen: buttons `HELP…`, `STOP…`, `No`, `Fire`, and `Health` in the
  "Call a service" group; "Is anyone hurt?", "What is happening",
  "Your alert was received", "Police/Health responder accepted. Help is on the way", "This alert is closed",
  "Alert cancelled", "This alert was marked as a false alarm. If you still need help, press HELP.";
  the `Timeline` and `Settings` tabs and the `Keyword` field.
- Device screen, failed activation (`e2e/tests/failure.spec.js`): buttons `Practice mode`,
  `Yes, start practice`, `End practice`, `This is real: send HELP`, `Silent help…`; "Practice. Nothing is
  sent.", "Practice: sending in", "I heard 1 clap. Clap 2 times again.", "No new alert was sent…".
- Responder web: the text and password fields of the sign-in form, `Sign In`, "Live",
  "No active incidents", "Says: fire", `#<incident number>`, buttons `Accept incident`,
  `Mark resolved`, `Yes, resolve`, and the checkboxes `Unit en route`, `Arrived on scene`,
  `Scene secured`.
- The alarm is read from the audio element's `play`/`pause`, not from the page.

The device screen is pointed at the node with `?ws=`. The node runs with `--simulate`; a spoken alert
is produced by sending it `inject_keyword`, `inject_claps` and `inject_modifier`.

## Live listening

The browser tests run the node through `e2e/fake_node.py`: the real node with a 440 Hz tone for a
microphone and a recogniser that hears nothing. `e2e/tests/listen.spec.js` counts the audio frames
each console receives. Server rules: `backend_tests/test_listen.py`; device rules:
`tests/test_live_listen.py`.
