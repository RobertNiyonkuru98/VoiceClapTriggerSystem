================================================================================
SRS ADDENDUM DRAFT  --  Multi-Actor Web Platform (FR 7-9)
Purpose: the current SRS (PDF) only models the household device. The system now
also has a Responder web portal and an Administrator web portal, plus a backend
API + real-time channel. This addendum extends the SRS to cover them.
How to use: save as  docs/SRS_ADDENDUM.md  in the repo (README already references
it), AND mirror the sections below into the PDF (product scope, user classes,
external interfaces, requirements) so the document matches the delivered product.
================================================================================

## 1.4 (extension) Product Scope -- multi-actor web platform

In addition to the household sound-trigger device, the system comprises a
cloud backend and two browser-based consoles:

* Emergency Responder portal (React SPA) — real-time "CAD" terminal that
  receives dispatched alerts over WebSocket, shows them on a map with
  priority/aging, and lets a responder acknowledge, follow a role-specific
  Standard Operating Procedure, add notes, and resolve the incident.
* System Administrator portal (React SPA) — oversight console for KPIs, event
  audit logs (CSV export), household/device management, responder account
  management, system logs, and guarded maintenance operations.

The backend (FastAPI + PostgreSQL) is the integration hub: the device POSTs
events to it, it persists them, and it broadcasts them in real time to the
matching responder role.

## 2.3 (extension) User Classes -- add the two web actors

| User Class | Interface | Characteristics |
|---|---|---|
| Emergency Responder | Responder web portal | Fire / Health / Police unit; logs in with a role-scoped account; receives only incidents of their category; acknowledges and follows SOP; multi-unit awareness (first-to-ack wins). |
| System Administrator | Admin web portal | Oversees KPIs, audit logs, registered households/devices, responder accounts, and system configuration/maintenance. |

## 3.x (extension) External Interface Requirements

3.1 User Interfaces (add):
 * Responder portal: live alert queue, map with incident markers, wait-time
   badges, directions deep-link, per-role SOP checklist, resolution notes.
 * Administrator portal: KPI dashboard + map, event audit table + CSV export,
   household CRUD, account management, system log feed, guarded danger-zone ops.

3.3 Software Interfaces (add):
 * Backend API (REST, JSON over HTTPS) — FastAPI.
 * Real-time channel (WebSocket) for push alerts and status updates.
 * PostgreSQL relational database (SQLAlchemy async / asyncpg).
 * JWT bearer authentication (HS256) for both web portals.

3.4 Communications Interfaces (add):
 * HTTPS REST: device -> backend (POST /api/dispatch); portals -> backend (REST).
 * WSS (secure WebSocket): backend -> responder portals (real-time alerts).

## FR 7 -- EMERGENCY RESPONDER CONSOLE (new functional group)

| Req ID | Requirement | Description |
|---|---|---|
| FR 7.1 | Role-scoped authentication | A responder logs in with an account whose role (fire/health/police) determines which incidents they may see. |
| FR 7.2 | Real-time alert receipt | The console receives newly dispatched alerts in real time (WebSocket) and raises an audible + on-screen alarm. |
| FR 7.3 | Incident geolocation | Each alert shows the household location on a map with address, phone, and a directions link. |
| FR 7.4 | Priority queue with aging | Incoming (unacknowledged) alerts are ordered oldest-first, with wait-time badges that escalate in urgency by colour. |
| FR 7.5 | Acknowledge with race guard | The first responder to acknowledge claims the incident; a second acknowledge attempt is rejected with a conflict so two units do not double-claim. |
| FR 7.6 | Role-specific SOP checklist | After acknowledging, the responder completes a sequential, role-appropriate SOP (e.g., Fire: En Route -> On Scene -> Contained). |
| FR 7.7 | Resolution notes + close | The responder records optional resolution notes and closes the incident (allowed only after SOP completion). |
| FR 7.8 | Multi-unit live sync | Status changes (acknowledge/resolve) are pushed to all connected units so no console shows a stale state. |
| FR 7.9 | Incident history | Each responder can review the incidents they resolved. |

## FR 8 -- SYSTEM ADMINISTRATOR CONSOLE (new functional group)

| Req ID | Requirement | Description |
|---|---|---|
| FR 8.1 | Admin authentication | Only the administrator role may access the admin portal and admin API routes. |
| FR 8.2 | KPI overview | Display live counts (pending/responded/total incidents) and average trigger-to-acknowledgement response time. |
| FR 8.3 | Global incident map | Show active incidents geographically with drill-down into incident context. |
| FR 8.4 | Event audit log | List all events with filters (category) and CSV export. |
| FR 8.5 | Household/device management | Create, edit, delete households and manage their device tokens. |
| FR 8.6 | Responder account management | Create responder/admin accounts and activate/deactivate them. |
| FR 8.7 | System log feed | View structured server-side logs (auth, dispatch, errors) with severity filtering. |
| FR 8.8 | Guarded maintenance | Destructive maintenance (reset events / wipe households) is admin-only and gated behind an explicit typed confirmation. |

## FR 9 -- BACKEND INTEGRATION, REAL-TIME & PERSISTENCE (new functional group)

| Req ID | Requirement | Description |
|---|---|---|
| FR 9.1 | Device dispatch ingestion | The backend accepts dispatch events from the household device and persists them. |
| FR 9.2 | Role-based routing | Each event is routed to the responder role matching its emergency category. |
| FR 9.3 | Real-time broadcast | Persisted events are broadcast over WebSocket to the relevant role(s). |
| FR 9.4 | Durable persistence | Users, households, and events are stored in a relational database. |
| FR 9.5 | Authentication & authorization | The backend issues and validates JWT tokens and enforces role-based access. |
| FR 9.6 | Aggregate statistics | The backend computes response-time and incident-count statistics for the admin KPIs. |
| FR 9.7 | Health endpoint | The backend exposes a health endpoint for monitoring/uptime checks. |

## Additional Non-Functional Requirements (extend NFR list)

| Req ID | Requirement | Description |
|---|---|---|
| NFR 6.1 | Real-time latency | Alerts reach connected responders within a few seconds of dispatch (target: <= 8 s trigger-to-acknowledgement). |
| NFR 6.2 | Availability | The publicly hosted system should be reachable via stable URLs (backend API + portal). |
| NFR 6.3 | Security | Passwords are salted+hashed; API access is token-gated; destructive operations are admin-only and confirmed. |
| NFR 6.4 | Concurrency safety | Two units acknowledging the same incident must not both succeed (server-enforced). |
| NFR 6.5 | Maintainability | Modular backend routes + componentised frontend; configuration via environment variables. |
| NFR 6.6 | Portability | Device may run as a packaged Windows executable; portals are browser-based (no install). |

## Appendix B (extension) -- System-level diagrams to add
Add these to the SRS analysis models (the reviewer wanted real UML, not a
flowchart):
 1. Deployment / Component diagram: [PyQt device] --HTTPS--> [FastAPI backend]
    --asyncpg--> [PostgreSQL]; [FastAPI] --WSS--> [Responder SPA]; [Admin SPA]
    --HTTPS--> [FastAPI]; both SPAs hosted on Vercel, backend on Render.
 2. Sequence diagram (dispatch path): Device -> POST /api/dispatch -> Backend
    persists -> WS broadcast -> Responder ack -> PATCH status -> WS status_update
    -> Admin overview refresh.
 3. State diagram: incident lifecycle  activated -> acknowledged -> resolved
    (plus cancelled), with the 409 conflict edge.
================================================================================
END OF ADDENDUM
================================================================================
