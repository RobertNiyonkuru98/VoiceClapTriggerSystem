# MTEAS progress

Last updated 2026-12-10 (all feature branches merged into `dev`). Legend: ✅ done and merged · 🔀 pushed, PR not merged yet · 🔧 yours to do · ⏳ waiting on hardware · ⬜ not started.

## Phase 0 - Demo-ready
| Item | Status | Notes |
|---|---|---|
| Backend live on Render with new `mteasdb` | ✅ | Health check and login probe OK |
| Vercel `VITE_API_URL` / `VITE_WS_URL` | 🔧 | Verify in the Vercel dashboard |
| CORS allowlist, JWT secret guard | ✅ | |
| End-to-end smoke test | ✅ | API, browser UI, headless desktop app |
| SRS addendum | 🔧 | `docs/SRS_ADDENDUM.md`: draft header/footer trimmed; still ⏳ mirror the sections into the PDF |

## Phase 1 - Hygiene and CI
| Item | Status | Notes |
|---|---|---|
| Untrack `.pyc`/logs, `.gitattributes` | ✅ | |
| CI (backend, frontend, firmware) | ✅ | First run was green |
| Pre-commit hooks | ✅ | `chore/pre-commit` |

## Phase 2 - Hardening
| Item | Status | Notes |
|---|---|---|
| Device-token auth, rate limiting | ✅ | |
| Alembic migrations | ✅ | 0001 baseline, 0002 system logs |
| Persistent system logs | ✅ | |
| WebSocket JWT handshake, atomic/authorized ack, DB-checked JWT | ✅ | |
| Admin input validation, real CORS in config page | ✅ | |
| Alert idempotency + stale flag | ✅ | `feat/alert-idempotency` (migration 0003) |
| Remove hard-coded DB password | ✅ | `fix/no-default-db-password`. The old password is still in git history: rotate it if reused anywhere |
| Pydantic Settings (validated config, fail-fast boot) | ✅ | `refactor/settings`, stacked on `fix/no-default-db-password`. Log: `docs/WORK_LOG_settings.md` |
| Post-deploy check (new commit live + DB reachable) | ✅ | `ci/deploy-healthcheck`. Log: `docs/WORK_LOG_deploy-check.md`. Optional secret `RENDER_DEPLOY_HOOK_URL` |
| Branch protection | 🔧 | |

## Phase 3 - UX
| Item | Status | Notes |
|---|---|---|
| Device heartbeat, Online/Offline | ✅ | |
| Delayed-alert badge, connection banner with auto-reconnect, persisted mute | ✅ | `feat/cad-ui-resilience` (needs `feat/alert-idempotency` first) |
| Admin alerts-per-day chart, responder workload | ✅ | `feat/admin-analytics` |
| Toasts, table pagination, chart legend | ✅ | `feat/frontend-polish`, stacked on `feat/admin-analytics`. Log: `docs/WORK_LOG_frontend-polish.md` |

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

## Still open
1. 🔧 Promote `dev` to `main` when you are happy (Render and the deploy check follow whichever branch you point them at).
2. 🔧 Branch protection: require the `ci` checks before merging. A missing `import os` reached `dev` because two PRs were merged without it (fixed in #20).
3. 🔧 Vercel: confirm `VITE_API_URL` / `VITE_WS_URL` point at the Render backend.
4. 🔧 SRS addendum: header/footer already trimmed; mirror the sections into the PDF.
5. 🔧 `render.yaml` names the database `mteas-db`; yours is `mteasdb`. Rename before any Blueprint re-sync.
6. 🔧 Rotate the old database password if it was reused (it is in git history).
7. ⏳ Hardware: Pi `--simulate` then real mic; build and flash the ESP32 (stage 1), then stage 2 (Wi-Fi + HTTPS).
8. ⬜ Optional: TypeScript, TanStack Query, structlog, Doppler; PCB (HW-3).

## Update 2026-12-17: device UI track (merged into dev, PRs #21-#27)
- ✅ Field-console UI refresh (responder workbench, admin Overview, token sweep)
- ✅ `pi/ui_server.py` localhost bridge, `GET /api/devices/me`, mic setting
- ✅ `device/` React device screen, setup wizard, live level meter, heard text, clap dots, mock server
- ✅ PyQt calm screen kept as the fallback (`gui/theme.py`)
- ⏳ Not verified on real parts: real mic and speech recognition, a real Pi, the kiosk scripts (`device/kiosk/`), browser rendering of the live feedback
- 📄 Next-agent notes: `docs/HANDOFF_NEXT.md`
