# MTEAS progress

Last updated 2026-12-09. Legend: ✅ done and merged · 🔀 pushed, PR not merged yet · 🔧 yours to do · ⏳ waiting on hardware · ⬜ not started.

## Phase 0 - Demo-ready
| Item | Status | Notes |
|---|---|---|
| Backend live on Render with new `mteasdb` | ✅ | Health check and login probe OK |
| Vercel `VITE_API_URL` / `VITE_WS_URL` | 🔧 | Verify in the Vercel dashboard |
| CORS allowlist, JWT secret guard | ✅ | |
| End-to-end smoke test | ✅ | API, browser UI, headless desktop app |
| SRS addendum | 🔧 | `docs/SRS_ADDENDUM.md`: trim draft header, mirror into the PDF |

## Phase 1 - Hygiene and CI
| Item | Status | Notes |
|---|---|---|
| Untrack `.pyc`/logs, `.gitattributes` | ✅ | |
| CI (backend, frontend, firmware) | ✅ | First run was green |
| Pre-commit hooks | 🔀 | `chore/pre-commit` |

## Phase 2 - Hardening
| Item | Status | Notes |
|---|---|---|
| Device-token auth, rate limiting | ✅ | |
| Alembic migrations | ✅ | 0001 baseline, 0002 system logs |
| Persistent system logs | ✅ | |
| WebSocket JWT handshake, atomic/authorized ack, DB-checked JWT | ✅ | |
| Admin input validation, real CORS in config page | ✅ | |
| Alert idempotency + stale flag | 🔀 | `feat/alert-idempotency` (migration 0003) |
| Remove hard-coded DB password | 🔀 | `fix/no-default-db-password`. The old password is still in git history: rotate it if reused anywhere |
| Pydantic Settings | ⬜ | |
| CD / post-deploy health check | ⬜ | Render now works, so this is unblocked |
| Branch protection | 🔧 | |

## Phase 3 - UX
| Item | Status | Notes |
|---|---|---|
| Device heartbeat, Online/Offline | ✅ | |
| Delayed-alert badge, connection banner with auto-reconnect, persisted mute | 🔀 | `feat/cad-ui-resilience` (needs `feat/alert-idempotency` first) |
| Admin alerts-per-day chart, responder workload | 🔀 | `feat/admin-analytics` |
| Toasts, pagination | ⬜ | |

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

## Merge order for the open PRs
1. `feat/alert-idempotency`, then `feat/cad-ui-resilience`
2. `fix/no-default-db-password`, `chore/pre-commit`, `feat/admin-analytics`, `docs/progress` (independent of each other; `README.md` may need a trivial conflict fix between a few of them)
