# MTEAS UI system: road signs

The identity is "Direction B: Icyapa (the sign)": heavy outlines, flat solid colour, and a fixed
shape for each service. Tokens live in `design/tokens.css`, icons in `design/icons/`, the font in
`design/fonts/`. Nothing imports them yet; `docs/UI_REBUILD_PLAN.md` says in what order they will.

## Rules

1. **Honest.** Only after a responder has accepted may any screen say help is coming.
2. **Never colour alone.** Every state has a shape, words and, on the home device, a sound.
3. **No reading needed at home.** Picture first, words second, a voice line for each state.
4. **One main action per screen.**
5. **Contrast.** 4.5:1 for text, 3:1 for key shapes and outlines. Smallest text is 14 px.
6. **Targets.** At least 48 px everywhere, at least 72 px for the home device's main buttons.
7. **Police, health and fire always use the same sign**, on every screen, sticker and poster.
8. **No real logos, no national emblems, no red cross** (it is a protected emblem).
9. **Works offline.** Font and icons ship with the app. No web font or icon CDN.
10. **Colours come from tokens.** Screens use the role tokens (`--mt-waiting-bg`), not the palette.

## Colour

| Token | Value | Use |
|---|---|---|
| `--mt-white` | `#FFFFFF` | page |
| `--mt-grey` | `#E7EAEF` | map, quiet fills |
| `--mt-ink` | `#111418` | text, outlines, HELP button |
| `--mt-muted` | `#454D58` | secondary text |
| `--mt-rule` | `#C5CBD4` | dividers only (too light for a key shape) |
| `--mt-blue` | `#0A49C2` | ready, main action |
| `--mt-red` | `#B0121B` | STOP at home, escalated at the desk |
| `--mt-yellow` | `#FFD21F` | waiting |
| `--mt-green` | `#0A6338` | help coming, accepted by me |

- Yellow is a fill with ink on it. Never yellow text, never yellow on white without an ink outline.
- At the desk, yellow means waiting and red means escalated, and nothing else. A selected row is
  shown with a thick ink outline, not with yellow.
- Night: set `data-mt-theme="night"` on the root element of the home device.

## Type

Overpass, self-hosted (SIL Open Font License, `design/fonts/OFL.txt`), weights 400, 700 and 900.

| Token | Size | Weight | Use |
|---|---|---|---|
| `--mt-text-count` | 128 px | 900 | countdown number |
| `--mt-text-sign` | 38 px | 900 | state title at home |
| `--mt-text-heading` | 28 px | 900 | address at the desk, service name |
| `--mt-text-title` | 24 px | 900 | person's name, section title |
| `--mt-text-large` | 20 px | 700 | timeline at home, second-language line |
| `--mt-text-body` | 16 px | 400 | body |
| `--mt-text-caption` | 14 px | 400 or 700 | the smallest size |

Sentence case. Capitals only on HELP, STOP and the desk state tags.

## Space and shape

- Spacing steps: 4, 8, 12, 16, 24, 32, 48 (`--mt-space-1` to `--mt-space-7`).
- Outlines: 4 px ink around tiles, buttons and panels; 2 px for table rows.
- Corners: 14 px for tiles and buttons, 8 px for small squares. Signs keep their own shape.
- No shadows, gradients or blur.
- Focus: 4 px `--mt-focus` outline, offset 2 px. On a blue or ink surface use a white outline.
- Motion: none needed to understand a state. The countdown ring may move. Respect
  `prefers-reduced-motion`. Nothing flashes more than three times a second.

## Service signs

| Service | Shape | Mark inside | File | English / Kinyarwanda (draft) | Backend category |
|---|---|---|---|---|---|
| Police | shield | person | `service-police.svg` | Police / Polisi | `police` (`danger` is the same service) |
| Health | circle | pulse line | `service-health.svg` | Health / Ubuvuzi | `health` |
| Fire | triangle | flame | `service-fire.svg` | Fire / Inkongi | `fire` |

The solid shield, circle and triangle are reserved for services. Do not use them for states.
Signs are drawn in `currentColor`; the mark uses `--mt-on-sign`. Inline the SVG to colour it.
Always put the word next to the sign.

## Alert states: home device

Icon names are files in `design/icons/`. Sounds are targets: most are not built yet.

| State | Shape and surface | Words | Sound and voice |
|---|---|---|---|
| Not listening | white panel, `state-not-listening` | Not listening. You can still press HELP. | none |
| Ready (listening) | blue panel, `state-listening` | Ready | one soft note on start |
| Clap heard | blue panel, `state-clap`, one dot per clap | Clap heard 1 of 2 | one click per clap |
| Choose service | white panel, `state-choose-service`, the three signs | Say Police, Health or Fire | spoken once |
| Countdown | red square `state-stop` with STOP, big number | Sending in 8 seconds. Press STOP. | a tick each second, spoken number |
| Sending | white panel, `state-sending` | Sending your alert. | one rising note |
| Saved, no connection | dashed ink border, `state-saved-offline` | No connection. Your alert is saved and we keep trying. If you can, shout for someone nearby. | two low notes, spoken |
| Could not send | ink border, diamond `state-failed` | Your alert could not be sent. Shout for someone nearby. | three low notes, spoken twice |
| Received, waiting | yellow panel, `state-received` | Your alert was received. Waiting for a responder. | spoken once |
| No answer yet | yellow panel with yellow and ink stripe edge, `state-no-answer` | No answer yet. We are still trying. | spoken every minute |
| Help is coming | green panel, ring and tick `state-help-coming` | A Health responder accepted. Help is on the way. (title: Help is coming) | three rising notes, spoken twice |
| Closed | white panel, `state-closed` | This alert is closed. | one soft note |
| Cancelled | white panel, `state-cancelled` | Alert cancelled. No one was alerted. | one falling note, spoken |
| False alarm | white panel, `state-false-alarm` | Marked as a false alarm. | one falling note, spoken |
| Test | dashed ink border, `state-test` | Test mode. Nothing was sent. | spoken once |
| Screen cannot reach the device | ink border, `state-unreachable` | This screen is not connected. Shout for someone nearby. | two low notes, repeated |

- "Cancelled" and "false alarm" are different. A false alarm **was** sent, so it must never say that
  no one was alerted.
- "Help is coming" appears only for the `accepted` status. If an admin accepted, say "The control
  room accepted."
- The words match `mteas/messages.py` and `device/src/lib/alertText.js`. Change all of them together.
- With several states at once, show the worst one: unreachable, could not send, saved, the rest.

## Responder states: desk

| State | Shape and surface | Words | Sound |
|---|---|---|---|
| Waiting | yellow row, ink-outlined tag, `state-received` | WAITING | alarm until no alert is waiting |
| Escalated | red tag, `state-no-answer` | ESCALATED | alarm, repeated |
| Accepted by me | green tag, `state-accepted` | YOURS | none |
| Accepted by another unit | white tag, ink outline, `state-accepted-other` | Unit name | none; alarm stops |
| Closed | white tag, `state-closed` | CLOSED | none |
| Cancelled | white tag, `state-cancelled` | CANCELLED | none |
| False alarm | white tag, `state-false-alarm` | FALSE ALARM | none |
| Connection lost | ink bar across the top, `state-saved-offline` | Connection lost. This list may be out of date. | one low note |
| Empty | `state-empty` | No alerts waiting. | none |
| Loading | `state-loading` | Loading alerts. | none |
| Error | diamond `state-failed`, with a Retry button | Could not load alerts. | none |

## Components

| Component | Spec |
|---|---|
| Service tile | full width, 4 px ink outline, 72 px sign, word 28 px, Kinyarwanda under it |
| HELP button | ink fill, 104 px high, `action-call` and HELP |
| STOP button | red fill, at least 92 px high, the word STOP; the only control that stops a countdown |
| State panel | top of the home screen; icon, title, one line |
| Step row | 48 px ink square with an icon, or the service sign; time; 2 px divider |
| Button | 4 px ink outline, white; the main action is blue fill; icon plus word |
| State tag (desk) | icon, word in 900 capitals, 3 px outline |
| Queue table | State, Where, Who, How, Open for; sorted by urgency |

## Not yet tested

Nothing here has been tried with users. Before release: test with people who read little, in
daylight, at night, on a cheap screen and with large text. A native speaker must check all
Kinyarwanda and every voice line. Two things to watch in testing:

- The help-coming mark is a hollow ring with a tick (an octagon was rejected: it reads as STOP).
  Check nobody confuses it with the solid Health disc.
- Check the black HELP button is found first, next to three large service signs.

## Checks

```
node scripts/check-contrast.mjs          # fails if a token pair is below WCAG AA
node scripts/audit-colors.mjs            # lists hard-coded colours; report only
```
