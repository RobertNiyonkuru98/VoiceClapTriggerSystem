# Work log: calm device screen (feat/device-calm-screen)

Presentational restyle of the PyQt6 GUI (`gui/app.py`) to the "calm device screen"
(handoff 2026-12-17 §3 and §4B; plan §3 "Device UI"). Branched from origin/dev.

## What changed
- New `gui/theme.py`: one colour-token block (canvas, tile, ink, muted, rule, action, wash,
  clay, amber), font stacks (Fraunces / Inter / Source Code Pro with system fallbacks), an
  app stylesheet, a `ListeningRing` widget, pill helpers, and pure `state_word()` /
  `state_colour()` functions.
- `gui/app.py` Dashboard: ring with the countdown numeral inside, serif state word
  ("Ready"/"Listening", "Keyword heard", "Clap heard N of M", "Alert in N"), CANCEL as the
  only large control, small Start/Stop button, thin mic meter, link pill, offline pill + note.
  The stylesheet is applied in `main()`. Old hard-coded hex colours were removed.
- Attribute names (`state_lbl`, `countdown_lbl`, `cancel_btn`, `start_btn`, ...) are kept.
  The state machine, 8 s window, dispatch/backend POST code, backend_client and the
  listener were not touched. Clay is used for the live countdown and offline; amber for
  pending states; they never share an element.

## Verified
- `python -m unittest discover -s tests -p "test_*.py"` in a temp venv with PyQt6, offscreen:
  80 tests (more than the 44 mentioned, because the Qt tests run), all OK.
- Rendered the Dashboard offscreen with `grab()` for idle and countdown (+2 spooled) and
  inspected the PNGs (deleted, not committed). Layout looked right at the default size.

## Not verified / caveats
- Fraunces, Inter and Source Code Pro are not installed here, so the render used fallback fonts.
- Real mic, TTS, and a live backend were not exercised; only the offscreen render was.
- The GUI has no household name or spool. The link pill shows the active profile name (or
  `household_name` if config ever has one). Its colour comes from the last backend POST
  result (green linked, clay offline) and starts amber if a token is set, clay if not.
- The offline pill and "saved messages will be sent" note are driven by
  `DashboardTab.set_spool_count(n)`, which nothing calls yet: the GUI's POST path does not
  spool (only `pi/node.py` does). Wiring it needs a behavioural change, left out on purpose.
- Settings and Event Log tabs only pick up the global stylesheet; they were not redesigned.
- The window is taller than the old 680 px default (the dev/dispatch panels sit below).
