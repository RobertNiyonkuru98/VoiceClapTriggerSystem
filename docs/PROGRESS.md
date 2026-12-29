# MTEAS progress

Last updated 2026-12-28. Everything below marked done is merged into `dev`; production (`main`) is older, see `docs/HANDOFF_NEXT.md`. Legend: ✅ done and merged · 🔀 pushed, PR not merged yet · 🔧 yours to do · ⏳ waiting on hardware · ⬜ not started.

## Phase 0 - Demo-ready
| Item | Status | Notes |
|---|---|---|
| Backend live on Render with new `mteasdb` | ✅ | Running an old version (`d79bf95` on 2026-12-28) |
| Vercel `VITE_API_URL` / `VITE_WS_URL` | 🔧 | Verify in the Vercel dashboard |
| CORS allowlist, JWT secret guard | ✅ | |
| End-to-end smoke test | ✅ | API, browser UI, headless desktop app |
| SRS addendum | 🔧 | `docs/SRS_ADDENDUM.md` covers FR 7-14; still to mirror into the PDF |

## Phase 1 - Hygiene and CI
| Item | Status | Notes |
|---|---|---|
| Untrack `.pyc`/logs, `.gitattributes` | ✅ | |
| CI (backend, frontend, device, browser tests, firmware) | ✅ | Green on `dev` 2026-12-28 |
| Pre-commit hooks | ✅ | Merged |

## Phase 2 - Hardening
| Item | Status | Notes |
|---|---|---|
| Device-token auth, rate limiting | ✅ | |
| Alembic migrations | ✅ | 0001 baseline, 0002 system logs, 0003 idempotency, 0004 alert answers |
| Persistent system logs | ✅ | |
| WebSocket JWT handshake, atomic/authorized ack, DB-checked JWT | ✅ | |
| Admin input validation, real CORS in config page | ✅ | |
| Alert idempotency + stale flag | ✅ | Migration 0003 |
| Remove hard-coded DB password | ✅ | The old password is still in git history: rotate it if reused anywhere |
| Pydantic Settings (validated config, fail-fast boot) | ✅ | Log: `docs/WORK_LOG_settings.md` |
| Post-deploy check (new commit live + DB reachable) | ✅ | Last run failed (live version did not change). Log: `docs/WORK_LOG_deploy-check.md`. Optional secret `RENDER_DEPLOY_HOOK_URL` |
| Branch protection | 🔧 | |

## Phase 3 - UX
| Item | Status | Notes |
|---|---|---|
| Device heartbeat, Online/Offline | ✅ | |
| Delayed-alert badge, connection banner with auto-reconnect, persisted mute | ✅ | Redesigned since (PRs #35, #45) |
| Admin alerts-per-day chart, responder workload | ✅ | Merged |
| Toasts, table pagination, chart legend | ✅ | Log: `docs/WORK_LOG_frontend-polish.md` |

## Phase 4 - Stack upgrades (optional)
| Item | Status |
|---|---|
| pytest + httpx tests | ✅ |
| TypeScript, TanStack Query, structlog, Doppler | ⬜ |

## Phase 5 - Hardware
| Item | Status | Notes |
|---|---|---|
| HW-0 TinkerCAD guide | ✅ | `docs/HARDWARE_TRACK.md` |
| HW-1 Pi node | ⏳ | Tested with fakes and `--simulate`; not on a real Pi |
| HW-2 C clap detector + FSM | ✅ | 64 C checks, parity-tested against Python |
| HW-2 ESP32 app (stage 1) | ⏳ | Never compiled with real ESP-IDF |
| HW-2 stage 2 (Wi-Fi + HTTPS) | ⏳ | After stage 1 builds on a board |
| HW-3 PCB | ⬜ | |

## Update 2026-12-17: device UI track (PRs #21-#28)
- ✅ Field-console UI refresh, `pi/ui_server.py` localhost bridge, `GET /api/devices/me`, mic setting
- ✅ `device/` React device screen, setup wizard, live level meter, heard text, clap dots, mock server
- ✅ PyQt screen kept as the fallback (`gui/`)

## Update 2026-12-28 (PRs #31-#51)
- ✅ Safety loop: honest status, false alarm, escalation; HELP and Police / Health / Fire buttons
- ✅ Two questions after an alert, quiet mode, offline speech (Vosk)
- ✅ New road-sign look (device and web), responder console redesign, admin "Live now", unsorted alerts
- ✅ Responders can read only their own service's alerts
- ✅ End-to-end and browser tests in CI
- ✅ Recorded voice playback (no recordings yet), Windows desktop app, one-way live listening (off by default)
- ✅ `scripts/start-local.ps1` / `stop-local.ps1` (this change)
- ⏳ Not verified: real microphone voice flow, live listening with real sound, desktop installer by a person,
  Pi, GPIO, kiosk, TinkerCAD, ESP32, real phones, real users

## Update 2026-12-29: people around the home
- ✅ Trusted people, community first responders, private link page, simulated SMS
  (`docs/PEOPLE_AROUND_HOME.md`, migration `0005`)
- ⏳ No real SMS; not tried with real people or phones

## When activation fails (Stage C, FR 16)
- ✅ Guided retry, practice mode, silent help (screen and GPIO), false-alarm history for responders
- ⏳ Not tried with a real microphone, real GPIO buttons, a touchscreen (elbow or foot) or real users

## Still open
1. 🔧 Release blockers: live-listening data-protection check, live demo passwords, voice flow on a real
   microphone, Render deploying `main`. Details in `docs/HANDOFF_NEXT.md`.
2. 🔧 Release `dev` to `main` by pull request, after the blockers.
3. 🔧 Branch protection: neither branch is protected.
4. 🔧 Vercel: confirm `VITE_API_URL` / `VITE_WS_URL` point at the Render backend.
5. 🔧 `render.yaml` names the database `mteas-db`; yours is `mteasdb`. Rename before any Blueprint re-sync.
6. 🔧 Rotate the old database password if it was reused (it is in git history).
7. 🔧 Kinyarwanda recordings; correct the user stories and activation rules drafts.
8. ⏳ Hardware: Pi `--simulate` then real mic; build and flash the ESP32 (stage 1), then stage 2 (Wi-Fi + HTTPS).
9. ⬜ Optional: TypeScript, TanStack Query, structlog, Doppler; PCB (HW-3).
