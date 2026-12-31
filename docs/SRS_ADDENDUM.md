# SRS Addendum — Multi-Actor Web Platform and Safety Loop (FR 7–13)

The original SRS models the household device only. This addendum extends it to
cover the delivered multi-actor system: the Emergency Responder portal, the
System Administrator portal, and the backend integration / real-time /
persistence layer. Mirror these sections into the PDF SRS so the document
matches the delivered product. Sections FR 10–13 onwards describe the code on `dev`
(28 Dec 2026). `main` is the production branch and may be behind `dev`. Nothing here has been
verified on real device hardware.

Where this addendum and the original SRS disagree (notably NFR 5.1), this addendum applies.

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
| FR 7.1 | Role-scoped authentication | A responder logs in with an account whose role (fire/health/police) determines which incidents they may see. An alert with no category ("Unsorted") is shown to every responder desk and any of them may accept it. |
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

## FR 10 -- DELIBERATE BUTTON TRIGGERS

| Req ID | Requirement | Description |
|---|---|---|
| FR 10.1 | HELP button | One press starts an alert with no voice or claps. It goes to the police (category `danger`). On screen, key H, or an optional GPIO button on a Pi. |
| FR 10.2 | Service buttons | Police, Health and Fire buttons on the device screen send to that service. |
| FR 10.3 | Same safety window | Button alerts use the same cancellable countdown (default 10 s, settable) with a STOP control. Extra presses during a countdown are ignored. |
| FR 10.4 | Voice and claps | The keyword (default "help") followed by the clap pattern (default 2) still works. A spoken service word chooses the service. If no word is recognised, the clap count does: 2 health, 3 fire, 4 police. |
| FR 10.5 | Triggers without voice | If offline speech is unavailable, voice triggers are switched off, the device says so, and the HELP button still works. |

## FR 11 -- HONEST STATUS, ESCALATION AND FALSE ALARMS

| Req ID | Requirement | Description |
|---|---|---|
| FR 11.1 | Honest status | The device shows and speaks: sending; received, waiting; no answer yet; help is coming; saved, no connection; could not be sent; closed. It says help is coming only after a responder has accepted. |
| FR 11.2 | Status follow-up | The device checks its latest alert every 3 s for up to 15 minutes. |
| FR 11.3 | Offline saving | An alert that cannot be delivered is saved and re-sent about every 30 s, keeping its original time. Alerts delivered late are flagged as old to responders. |
| FR 11.4 | Escalation | An alert not accepted 60 s after the server received it (configurable) is marked ESCALATED on responder and admin screens. It only informs: nothing extra is dispatched and nobody is texted or called. |
| FR 11.5 | Resident false alarm | After delivery, the resident can mark the alert a false alarm, with a confirm step. Responders are told. |
| FR 11.6 | Responder false alarm | A responder can mark an alert a false alarm, with optional notes. Once accepted, only that responder or an administrator can. |
| FR 11.7 | Statistics | False alarms are counted separately and left out of response-time figures. |

## FR 12 -- THE TWO QUESTIONS AND QUIET MODE

| Req ID | Requirement | Description |
|---|---|---|
| FR 12.1 | Questions after sending | After delivery the device asks "Is anyone hurt?" then "What is happening? Fire, medical, or danger?", by voice and large buttons. Each is repeated once, then recorded as no answer. If the person already named the service (a service button, or a service word after the claps), the second question is not asked: that service is recorded as the answer. |
| FR 12.2 | Never blocks the alert | The alert is sent first. The questions cannot delay, change or cancel it. |
| FR 12.3 | Answers to responders | Answers appear on the responder screen. "Fire" or "medical" also alerts that service; the original service keeps the incident and is the one that closes it. |
| FR 12.4 | Quiet mode | A button (or a setting) stops the device speaking and listening while an alert is open, for someone who must stay silent. Questions stay on screen. |

## FR 13 -- OFFLINE SPEECH

| Req ID | Requirement | Description |
|---|---|---|
| FR 13.1 | On-device recognition | Speech is recognised on the device (Vosk, English model). No audio is sent. |
| FR 13.2 | Online speech is opt-in only | Google recognition is used only if a person selects it in Settings; audio then leaves the machine. There is no automatic fall-back to it. |

## FR 14 -- LIVE LISTENING (one way, opt-in)

Design and privacy detail: `docs/LIVE_LISTENING.md`. **Not to be released before the data-protection
check in that file is done.**

| Req ID | Requirement | Description |
|---|---|---|
| FR 14.1 | Off by default | Only a person at the home device can turn it on (Settings or setup, with a plain explanation). No server or responder can. |
| FR 14.2 | Who can hear | Only during an open alert of that household, only after a responder has accepted it, only that responder or the accepting responder of an added service. Never an administrator. One listener at a time. |
| FR 14.3 | Deliberate | Nothing is sent until that responder presses "Listen". |
| FR 14.4 | Visible at home | A screen shows "A responder can hear you" and a large "Stop listening to me" button, and the device says it once. Without a screen showing the sign, no audio is sent. |
| FR 14.5 | Stops | On resolve, false alarm, cancel, quiet mode, "Stop listening to me" (final for that alert), the setting turned off, the responder stopping or leaving, or after 5 minutes of listening in total per alert. |
| FR 14.6 | Nothing kept | Audio is relayed and played, never stored. The server logs only that a session started or stopped, and by whom. |
| FR 14.7 | One way | The home hears nothing from the responder. |
| FR 14.8 | Degrades silently | With an older device or server the responder is not offered "Listen"; alerts work as before. |

## FR 15 -- PEOPLE AROUND THE HOME

Design, security and privacy detail: `docs/PEOPLE_AROUND_HOME.md`. SMS is simulated: nothing is sent.

| Req ID | Requirement | Description |
|---|---|---|
| FR 15.1 | Trusted people | A household chooses up to 5 (name, phone, relation) from its own device, and can remove them at any time. |
| FR 15.2 | Told at once | Each alert sends each of them a message with their own link, at the same time as responders are alerted. |
| FR 15.3 | The link | One alert, unguessable, expiring, no login. Shows who needs help, the address only if allowed for that person, "I'm going" and "I can't". |
| FR 15.4 | Seen by home and responders | The home shows and says who is coming, never as official help. The responder screen lists answers. |
| FR 15.5 | Closing | A false alarm or resolve is shown on the link page, which stops showing the name and address. |
| FR 15.6 | Community first responders | Register to a sector; told of health alerts there only after administrator approval; can be suspended. |
| FR 15.7 | Demo outbox | An administrator can read the simulated messages; off in production by default. |

## FR 16 -- WHEN ACTIVATION FAILS

| Req ID | Requirement | Description |
|---|---|---|
| FR 16.1 | Guided retry | After too few claps, or a word after the claps that names no service, the device says what went wrong and takes the claps again without the keyword, once. A second failure says how to use HELP. A failed attempt never sends an alert. Silence after enough claps (or a noise heard as "the", "huh" and the like) is not a failure: the clap count chooses the service, as before. Buttons are never held up. |
| FR 16.2 | Practice mode | Started on the home screen with a second confirming press; refused while an alert is counting down or open. The word, claps, buttons, countdown, STOP and an example of "help is coming" are rehearsed. Nothing reaches the backend, trusted people or responders. A dashed banner and frame are on every screen and it is announced aloud. Ends by itself after 5 minutes. |
| FR 16.3 | Real help during practice | "This is real: send HELP", or holding HELP (button, key H or GPIO) for 2 s, leaves practice and starts a real countdown. A short press is a rehearsal. A practice countdown that is running when practice ends or the device shuts down is dropped, never sent. News of a real alert saved earlier ends practice. |
| FR 16.4 | Silent help | A large "Silent help" plate on Home, held 1.5 s, or a second GPIO button (in practice, holding that one on to 3 s is real; on screen use "This is real" or hold HELP). The alert goes to the police with the same cancel window, and the device makes no sound until that alert is over (quiet mode, FR 12.4), also if HELP is pressed again meanwhile. |
| FR 16.5 | False alarm history | A responder sees how many other alerts of that home were closed as false alarms in the last 30 days, with "Respond as usual". It changes nothing about who is alerted, the order of the queue, or what can be accepted. |

## FR 17 -- WATCH MY HOME

Design, wiring and limits: `docs/WATCH_MODE.md`. Tried with a simulated door only.

| Req ID | Requirement | Description |
|---|---|---|
| FR 17.1 | Two modes | The household turns the watch on as "Sleeping" (at once) or "Away" (after an exit delay). The state is on screen and spoken. |
| FR 17.2 | Turning it off | By default no PIN. A household may set a 4-number PIN, which is then required. |
| FR 17.3 | Door trigger | A closed door that opens starts an entry delay with a spoken warning; if the watch is not turned off, police and trusted people are told. Sleeping has a silent choice. |
| FR 17.4 | Lower certainty | Such an alert says "door opened while watched" everywhere it is shown, never that a person asked for help. |
| FR 17.5 | Restart | The watch survives a restart, and a restart never raises an alert. |
| FR 17.6 | Sensor health | An open, broken or unplugged sensor is shown; the screen never says "watching" then. |

## FR 18 -- HELP THREE TIMES (for someone who can not clap)

For tied or injured hands. Home device (`mteas/listener.py`) and Android app (`mobile/src/lib/voice.js`).

| Req ID | Requirement | Description |
|---|---|---|
| FR 18.1 | Household option, off | Off by default. Turned on in the device's Settings or the app's "This phone", after a second confirming press that states the false alarm risk. One press turns it off. Nothing from a server changes it. |
| FR 18.2 | Counting | Three of the keyword within 15 seconds start the trigger: in one utterance or over several recordings, also while the device is waiting for claps. A mis-hearing counts exactly as it does for the single keyword. 15 s covers the first HELP, the spoken reply and the clap window. |
| FR 18.3 | Own voice | A recording the device spoke into is not counted. |
| FR 18.4 | Keyword then claps | Unchanged. The first keyword still asks for claps (and says "or keep saying help"). |
| FR 18.5 | Which service | The device asks once for Police, Health or Fire. Silence, more "help" or any other speech means none was named: the alert is unsorted and every service is told. No retry. The clap map does not apply. |
| FR 18.6 | Never immediate | The usual countdown with STOP. |
| FR 18.7 | Practice | On the home device practice mode rehearses it and nothing is sent; HELPs heard in practice are not carried into real use. The Android app has no practice mode. |

**False alarm risk.** This drops the second check. A person nearby, a child playing, a television, a radio
or a film saying "help" three times within 15 seconds starts a countdown, and if nobody stops it, all
services are alerted. The HELPs need not be consecutive words. The countdown is the only guard.

Measured with a robot voice (`mobile/test/hearing/`, app rules; in brackets the open reading alone, as
the home device uses): "help help help" reached three in one recording 76 of 96 times (76). A similar
word said three times did so 13 of 45 times (10), mostly "held held held" and "health health health"
(4 of 5 each); "go to hell" sentences 3 of 5. None of 116 unrelated sentences, 105 single similar words
or 6 noise recordings did. Ordinary talk with "help" in it gave no three in one recording (20
recordings, 20 HELPs), but such HELPs add up across 15 seconds. A person in a room has not been
measured.

## Privacy rules

1. Audio is not recorded or stored. With the default offline engine it never leaves the device, except
   during live listening (FR 14), which the household must have turned on.
2. No cameras.
3. The recognised words of a real alert (keyword, service word) **are** sent to the server with the alert, and the device keeps a local text log of triggers.
4. A countdown that is stopped alerts nobody, but a "cancelled" record is still sent to and stored by the server.
5. A device can read and change only its own household's alerts, and never learns a responder's name.
6. Responders see the household name, address, phone and location for incidents shown to them.
7. The local device screen link accepts only the same machine; the device token is masked.
8. Not yet defined: how long data is kept, consent wording, and a data-protection review.

## Non-functional changes

| Req ID | Requirement | Description |
|---|---|---|
| NFR 5.1 (replaces the original) | Protection against accidental alerts | A voice alert needs the keyword **and** the clap pattern, unless the household turned on "HELP three times" (FR 18). A **deliberate button press** (HELP or a service button) is also a valid trigger, because someone who is tied, gagged or unable to speak must still be able to call for help. Every trigger has the cancellable countdown. |
| NFR 6.7 | Honesty | No screen or voice line may claim help is coming before a responder accepts. |
| NFR 6.8 | Usable without reading | Icons, spoken lines and large buttons. Only English is available today. |

## User stories

Status: **Done** = in the code and tested with simulated or mocked inputs (not proven on real hardware);
**Part** = partly done; **Planned** = not built. The stories are a draft awaiting the owner's correction.

| ID | As a... I can... | Status |
|---|---|---|
| H1 | person at home, raise an alert by voice and claps, without touching anything | Done |
| H2 | person at home, cancel a mistake during a countdown | Done |
| H3 | person at home, say or press which help I need | Done |
| H4 | person at home, see and hear that my alert arrived and someone is coming | Done |
| H5 | person at home, say it was a false alarm | Done |
| H6 | person at home, test the device without alerting anyone | Done (practice mode, FR 16) |
| H7 | person at home, know when the device is offline and what to do | Done |
| H8 | person who cannot speak, use a button | Done |
| H9 | person at home, have a family member told | Part (simulated SMS with a private link) |
| H10 | person at home, choose whether a responder may listen, see when they can, and stop it | Done |
| C1 | caregiver, be told when the person I look after raises an alert | Planned |
| O1 | owner, register my home and get a device token | Done |
| O2 | owner, set up the device step by step | Part |
| O3 | owner, add household members and medical notes | Planned |
| O4 | owner, manage it from my phone | Planned |
| R1 | responder, get a loud alert for my service (and unsorted ones) | Done |
| R2 | responder, see where it is, who lives there, and get directions | Done |
| R3 | responder, accept an incident so two units do not go by mistake | Done |
| R4 | responder, follow my checklist, add notes and close | Done |
| R5 | responder, send "on the way" and "arrived" to the household | Part (only "accepted") |
| R6 | responder, hand over or ask for backup | Planned (a fire/medical answer adds that service) |
| R7 | responder, call the household from the incident | Part (phone number shown as a link) |
| R8 | responder, mark a false alarm | Done (reason is optional) |
| R9 | responder, listen to the home of an incident I accepted, if the home allows it | Done |
| A1 | administrator, approve and manage responder accounts | Done |
| A2 | administrator, manage households and devices | Done |
| A3 | administrator, see live counts, response times and the audit log | Done |
| A4 | administrator, be warned when nobody accepts and escalate | Part (warning only) |
| A5 | administrator, be told when a device is offline for long | Part (online/offline shown, no warning) |

## User flows

Solid lines are built; dotted lines are planned.

```mermaid
flowchart TD
    I[Ready] -->|keyword then claps| C[Countdown]
    I -->|HELP or service button| C
    C -->|STOP| X[Cancelled: nobody alerted]
    C -->|time runs out| S[Sending]
    S -->|no connection| Q[Saved, retried]
    Q -->|connection returns| W[Received, waiting]
    S -->|delivered| W
    S -->|refused| F[Could not send: shout for someone]
    W --> A2[Two questions, answered or not]
    W -->|60 s with no accept| E[No answer yet: escalated]
    W -->|responder accepts| H[Help is coming]
    E -->|responder accepts| H
    H -->|responder closes| Z[Closed]
    W -->|false alarm| FA[False alarm]
    E -->|false alarm| FA
    H -->|false alarm| FA
    H -.->|planned| AR[On the way / arrived]
    W -.->|planned| CG[Tell caregiver or family]
```

```mermaid
sequenceDiagram
    participant D as Home device
    participant B as Backend
    participant R as Responder
    participant A as Admin
    D->>B: POST /api/dispatch
    B-->>R: new alert (WebSocket)
    D->>B: GET alert status (every 3 s)
    D->>B: POST answers
    B-->>R: answers
    opt nobody accepts in 60 s
        B-->>R: escalation
        B-->>A: escalation
    end
    R->>B: PATCH status (accept)
    B-->>D: accepted (on next status check)
    R->>B: PATCH status (resolved or false alarm)
    R-->>D: PLANNED (not built): on the way, arrived, spoken messages
```

```mermaid
flowchart LR
    subgraph Admin
      L[Sign in] --> O[Overview and Live now]
      O --> M[Households, devices, accounts]
      O --> G[Audit log and export]
      O -.->|planned| N[Escalate or be warned of offline devices]
    end
```

## What is not built

* Suspected-emergency detection from distress sounds ("Are you OK?"). It needs consented test sounds first.
* Talk-back (two-way voice). Live listening is one way only (FR 14).
* Real SMS (the provider is a fake, FR 15); GSM fall-back; missed check-in.
* "On the way" and "arrived" messages from responders.
* Kinyarwanda prompts; recorded voice files.
* Desktop installers; Android app; public distress station.
* Battery backup and custom circuit board. The Raspberry Pi and ESP32 code has not run on real boards.
  The ESP32 app triggers on claps only and does not send to the server.

## How this was checked

Automated engine, backend (real PostgreSQL) and device-screen tests, browser tests with a real backend and a
simulated device, and 64 firmware C checks (see `docs/WORK_LOG_*.md`). Speech recognition was measured on
synthetic voices only. **Not verified:** a real microphone and speaker, a Pi, GPIO buttons, a touchscreen,
real users, and the release on the production site.

## Addendum: lost connection, power and backup text (2026-12-31)

* The home device shall say and show when the connection to the server is lost and when it returns.
* The home device shall show and say when it runs on battery or the battery is low, where its hardware
  can sense it. Responders and administrators shall see that state, and that a device is silent.
* When an activated alert can not reach the server, the device shall text the household's trusted
  people once, without claiming anyone received it, and the alert shall still reach the server once.

Status: implemented with a simulated power source and a simulated GSM modem; no hardware tried.
Details: `docs/POWER_AND_BACKUP.md`.
