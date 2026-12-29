# MTEAS data protection check (DRAFT for the owner to review)

**This is not legal advice.** It is an engineer's reading of the code (branch `dev`, 2026-12-29) and of
Rwanda's Law No. 058/2021 on the protection of personal data and privacy. A lawyer or the Data
Protection and Privacy Office (DPO) should check it before real households use MTEAS. Nothing here has
been approved. Items marked **UNKNOWN** could not be settled from the code or from the pages opened.

## 1. The short answer

MTEAS is **not ready for real households** from a data protection point of view:

1. No privacy notice and almost no consent step exist (Art. 42, Art. 6). The one exception is a
   checkbox on the volunteer signup page.
2. Health information ("health" alerts, "Is anyone hurt?") is **sensitive personal data** (Art. 3, 10).
3. The hosted server is very likely in the USA. Storing data outside Rwanda needs a registration
   certificate that authorises it (Art. 50).
4. Nobody is registered with the supervisory authority yet as far as the repository shows (Art. 29).
   **UNKNOWN:** only the owner knows.
5. Alerts, household records and logs have no time limit (Art. 37, 52).
6. Two security weaknesses found while checking (section 4, risks R1 and R2).

## 2. What is collected, where it goes, how long it stays

"Server" = the FastAPI backend and its Postgres database.

### Household, alerts and accounts

| Data | Where from | Who sees it | How long | Consent / notice today |
|---|---|---|---|---|
| Household name, address, map position, phone, sector | signup page (the browser's location is requested) or admin | admin; responders, with each alert they are alerted to; name only or name and address on helper links | until an admin deletes the household | none |
| Device token (a secret) | made by the server | admin; **also responders** (R1) | with the household **and in every alert** | n/a |
| Each alert: time, keyword, clap count, category, the words said after the claps, dispatch text, cancelled or not, answers "hurt" and "situation" | the home device or phone app | admin; responders of that category (all responders if the category is unknown) | **no limit**; only "reset events" (deletes all). Deleting a household keeps its alerts, unlinked but with the token | none |
| Responder notes, who accepted and when | responders | admin, responders | with the alert | none |
| Last time the device was seen | heartbeat | admin | with the household | none |
| Staff accounts: username, password hash, role | signup or admin | admin | **no delete function**; accounts can only be switched off | none |
| System log: **household name and address** at signup, **device token** on every alert, usernames at login (also failed ones) | server | admin | newest 5000 rows (a count, not a time) | none |
| Caller's IP address | every request | rate limiter (memory); server access log | limiter: memory only. Host logs: **UNKNOWN** | none |

### Live listening (see [LIVE_LISTENING.md](LIVE_LISTENING.md))

| Point | Fact from the code |
|---|---|
| What | the sound of the room around the home device, which can include anyone there |
| Where | device → server memory → the one responder who accepted. Not written to disk, not stored |
| Kept | audio: not at all. Log lines "started/stopped, by whom": with the system log |
| Controls | off by default; switched on only on the device; needs a screen showing "A responder can hear you" (also spoken); "Stop listening to me"; quiet mode; 5 minutes per alert |
| Gaps | no recorded consent; other people and children in the room have not agreed; a responder could record with their own equipment |

### Trusted people and community volunteers (see [PEOPLE_AROUND_HOME.md](PEOPLE_AROUND_HOME.md))

| Data | Where it goes | Kept | Consent / notice today |
|---|---|---|---|
| Trusted person: name, phone, relation, may see address | server; typed by the household | until the household removes them or is deleted | **none from that person** (Art. 14: data should come from the person, or with their consent) |
| Volunteer: name, phone, sector, status | server | until an admin removes them | checkbox "Keep my name and phone for this..."; **the tick is not stored**, so consent can not be shown later (Art. 6) |
| Alert link: hash of the token, expiry, "going / cannot", time | server | the link stops working after 120 minutes, but **the row stays** until the alert or that person is deleted | none |
| Simulated SMS: phone number and link | server memory only, last 200 messages; admin can read it outside production | until restart | n/a: **no real SMS is sent** |

The household sees the names of volunteers who were told. A volunteer sees the household name, and the
address only if the household allows it.

### The home device (Raspberry Pi, desktop) and the Android app

| Data | Where | Kept |
|---|---|---|
| Microphone sound for keyword and claps | processed on the machine (Vosk), not saved | not kept |
| If someone **chooses** the `google` speech engine | **everything heard while listening is sent to Google** | Google's terms: **UNKNOWN** |
| `emergency_events.log`: words heard, claps, categories, alerts | file on the device | **never trimmed** |
| `mteas_spool.jsonl`: alerts that could not be sent | file on the device | until sent, at most 200 (`.corrupt` file: no limit) |
| `mteas_config.json`: device token and settings | file on the device | until deleted |
| Optional email dispatch (desktop; off by default) | the dispatch text goes to the configured mail server | the mail provider's: **UNKNOWN** |
| Android app: device token, household name, unsent alerts, current alert | the app's private storage, excluded from backup | until unlinked or uninstalled |
| Android app: microphone, location, contacts | **not requested** | n/a |
| Android app: QR scan (Google Play services), spoken lines (the phone's text-to-speech) | Google / phone maker | what they receive: **UNKNOWN** |

See [ANDROID_APP.md](ANDROID_APP.md). The ESP32 firmware sends nothing yet.

### The web app and outside services

| Service | Gets | When |
|---|---|---|
| Render (server and database) | everything in the server tables above | always. `render.yaml` sets no region, and Render's default is **Oregon, USA** ([blueprint docs](https://render.com/docs/blueprint-spec)); no Render region is in Africa ([regions](https://render.com/docs/regions)). **Confirm in the Render dashboard** |
| Vercel (web pages) | visitors' IP addresses and page requests; helper link tokens stay after `#` and are not sent | every visit. Log retention **UNKNOWN** |
| OpenStreetMap tiles | visitor IP and the map area | household signup page |
| Esri (ArcGIS) tiles | visitor IP and the map area, so roughly where an alert is | admin and responder maps |
| unpkg.com | visitor IP | loading the map library |
| Google Maps | the home's coordinates | only when someone clicks "directions" |

The browser keeps the sign-in token (valid 24 hours) and two display preferences.

## 3. What Law 058/2021 asks for

Source: the DPO's online copy of the law, opened 2026-12-29. The Official Gazette PDF link on
cyber.gov.rw returned "not found", so **check the wording against the gazette**.

| Article | In plain words | MTEAS today |
|---|---|---|
| 2 | applies to processing in Rwanda, and to outsiders processing data of people in Rwanda | applies |
| 3 | health status and family details are *sensitive* data | alerts and answers can reveal health |
| 6, 7, 8 | consent must be free, informed, for a stated purpose, provable, and as easy to withdraw as to give, in a language the person understands | not built |
| 9 | under 16: consent of the parent or guardian (not needed where vital interests are at stake) | not considered |
| 10, 11 | sensitive data only on listed grounds (consent, vital interests, ...); extra safeguards such as encryption or pseudonyms | no ground written down |
| 16, 17 | log access and disclosure of data; keep a record of processing activities | partial log; no record |
| 18 to 24 | rights to see, correct, erase, object, restrict, move data; answers within 30 days for several | no process; no way to delete one alert or one account |
| 29, 30 | **register** with the supervisory authority (the cyber security authority) | **UNKNOWN**, assume not done |
| 37 | keep only what is needed, only as long as needed | no time limits |
| 38 | security measures; a **data protection impact assessment** where risk is high, including new technologies | none written |
| 39 | a controller outside Rwanda names a representative in Rwanda | depends on who the controller is |
| 40 | a **data protection officer**, among others where a company or legal entity does the processing | depends on who the controller is |
| 42 | tell people who you are, why, who receives it, how long, their rights, transfer abroad | no notice |
| 43, 44 | tell the authority of a breach within **48 hours**, full report within **72 hours** | no plan |
| 45 | tell affected people about a high-risk breach | no plan |
| 46 | have a lawful basis (consent, contract, vital interests, legitimate interests, ...) | not written down |
| 47 | technical security, checked and updated | partly |
| 48, 49 | sharing abroad: authorisation, consent or a listed necessity; a written contract | none |
| 50 | store in Rwanda, unless the registration certificate authorises storage outside | likely not met |
| 52 | destroy data when the purpose is over | not done |
| 53, 56, 60, 62 | penalties. Missing registration, records or officer: administrative fine RWF 2 to 5 million or 1% of turnover (53). Unlawful processing of sensitive data is a **crime** (60: 7 to 10 years and RWF 20 to 25 million); companies: 5% of turnover (62) | reason to do this first |

Law pages: [general provisions](https://dpo.gov.rw/dpp-law/general-provisions),
[processing and quality](https://dpo.gov.rw/dpp-law/processing-and-quality-of-personal-data),
[rights](https://dpo.gov.rw/dpp-law/rights-of-the-data-subject),
[registration](https://dpo.gov.rw/dpp-law/registration-of-a-data-controller-and-a-data-processor),
[obligations](https://dpo.gov.rw/dpp-law/obligations-of-the-data-controller-and-the-data-processor),
[sharing, storage, retention](https://dpo.gov.rw/dpp-law/sharing-transferstorage-and-retention-of-personal-data),
[offences](https://dpo.gov.rw/dpp-law/misconducts-offences-and-sanction). The DPO also publishes a
[guide for small businesses](https://dpo.gov.rw/fileadmin/DPO/ComplianceTools/GUIDE_ON_PERSONAL_DATA_PROTECTION_FOR_MICRO__SMALL_AND_MEDIUM_ENTERPRISES__MSMES_.pdf).

## 4. Main risks, worst first

| # | Risk | Suggested fix (not done) |
|---|---|---|
| R1 | `GET /api/events` returns `device_id`, which **is the household's device token**, to responders. With it someone can send false alerts for that home, read its trusted people with their phone numbers, and add or remove them | return the household number, never the token; rotate tokens |
| R2 | The device token is written to the system log on each alert (and unknown tokens when rejected) | log the household number; clear old rows |
| R3 | Someone at home, or with the device, turns listening on or changes trusted people without the others knowing | decide who may change settings; consider a PIN |
| R4 | A home microphone is heard by others in the room who did not agree | clear notice at the device; ask a lawyer whether vital interests covers an emergency |
| R5 | Data stored abroad without authorisation | register and ask for storage authorisation, or host in Rwanda |
| R6 | A forwarded helper link works for whoever opens it, until it expires | keep expiry short; say so in the message |
| R7 | History of alerts per home grows for ever | a retention period and automatic deletion |
| R8 | Demo accounts and demo passwords exist in development and on a demo deployment (`MTEAS_SEED_DEMO=1`) | never use them with real data |

## 5. Decisions for the owner

- [ ] Who is the **data controller** (you, the university, an organisation)? Registration, officer and representative duties follow from it.
- [ ] Register with the DPO, including authorisation for storage outside Rwanda, or move hosting to Rwanda.
- [ ] Lawful basis per purpose, and the ground for health data (Art. 10, 46).
- [ ] Privacy notice and consent wording in Kinyarwanda, English and French as needed; record who agreed and when.
- [ ] Retention periods: alerts, logs, link rows, volunteers, device files.
- [ ] Rule for children under 16 and for other people in the room.
- [ ] A way to answer "show me / correct / delete my data" within 30 days.
- [ ] Breach plan with the 48 and 72 hour steps.
- [ ] Written contracts with Render and Vercel (Art. 49).
- [ ] Data protection impact assessment, live listening first.
- [ ] Fix R1 and R2 before any real household.

## 6. Not checked

The live deployments and their settings; Render and Vercel log retention; any regulation or guidance
made under the law beyond the pages listed; what Google, Esri, OpenStreetMap or unpkg keep; sector
rules (telecom, health); behaviour on real phones and boards.
