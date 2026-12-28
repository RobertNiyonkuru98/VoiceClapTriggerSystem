# Work log: responder CAD terminal v2 (feat/cad-terminal-v2)

Frontend only. No API, backend, alarm, mute or reconnect behaviour changed. The acknowledge request and its
409 handling are unchanged. No new dependencies. Colours come from the existing tokens; one derived tint was
added (`--color-accent-deep`) so clay text passes contrast on washes.

## What changed
- Layout: queue + incident (the separate checklist column is gone). Below 1280 px the sidebar becomes a top bar;
  at 700 px and under it is one column. The old 64 px top bar is removed.
- Queue: escalated first, then oldest waiting, then mine, then other units'. Each row shows what, where, how
  long, and who, in words as well as colour.
- A banner stays while anything is unaccepted (muted or not); it turns solid clay when escalated.
- One primary action per state: Accept, then the next checklist step, then Mark resolved (now confirmed).
- Timeline, phone with Call and Copy, history with false alarms, caller and timeline.
- Keys: arrows or J/K move, A accepts, Escape cancels a confirmation. No key resolves or closes. Shortcuts can
  be switched off.
- Failures are visible: load, history, accept and resolve errors, and a connection-lost banner.
- Fixed: selection jumping after accept, map reset every second, checklist lost on refetch, resolve offered on
  another unit's incident.
- Profile: removed the non-functional duty toggle, invented clearance level and disabled password form.
- "Silence alarm" is now "Mute alarm" (it always muted later alarms too).
- The map shows the open incident only (previously all incidents joined by dashed lines).
- `BaseMap` (shared with admin): new `legend` prop (default on) and marker titles for screen readers.
- `LiveFeed.jsx` was patched; the base64 alarm sound line is byte-identical.

## Verified
Mocked API and WebSocket, headless Chrome, police role, 21 states at 1440x900, 1024x768 (touch) and 390x844
(touch). Screenshots and `checks.json`: Obsidian vault, `PROJECTS/MTEAS-CAD-audit/before|after`.

| | before | after |
|---|---|---|
| axe rules violated (incl. color-contrast) | 3 | 0 |
| text nodes under 14 px (map attribution excluded) | 3051 | 0 |
| touch targets under 44 px (map excluded) | 320 | 0 |
| worst horizontal overflow | 476 px | 0 |

A behaviour script (keyboard, accept once, confirmations, copy, ticks across reconnect) passed 21/21.
`npm ci`, `npm run lint` (3 warnings, all present before) and `npm run build` pass.

## Not verified
- No real backend, device, or deployed environment. No real screen reader, physical tablet or phone.
- Audible alarm and desktop notifications (code untouched). Map tiles were stubbed.
- Fire and medical roles were not screenshotted; they differ in labels only.

## Needs a backend change (not done)
- `resolved_at` / `closed_at`: resolved and false-alarm times are shown without a time.
- `escalated_at`, kept after acceptance: escalation is shown without a time and is lost on reload once accepted.
- History is filtered in the browser from the newest 100 closed events of all units; needs a `responder` filter
  and paging.
- Checklist progress is not stored; it is lost on reload.

## Left as is
- The alarm keeps ringing if another unit accepts the only waiting alert (alarm behaviour was out of scope).
- A later alert or an escalation does not sound again while the alarm is already active or muted.
- Map marker colours are hard-coded hex in `BaseMap`; for the coming visual identity pass.
