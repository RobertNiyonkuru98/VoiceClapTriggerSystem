# Work log - device web UI (feat/device-web-ui)

Branch from `origin/feat/ui-field-console`. New folder `device/` only, plus this file.

## Built
Vite + React app: Home, Timeline, Settings, Developer panel, 4-step setup wizard; protocol reducer
(`device/src/lib/reducer.js`), event sentences, WebSocket client with backoff, mock engine (`device/mock/server.mjs`).

## Verified (run from a scratch copy outside the repo, Node 20)
- `npm run lint` clean; `npm run build` succeeds.
- `npm test`: 14 node:test cases covering every server message type, unknown/malformed frames, sentences, `?ws=` parsing, backoff.
- `npm run check:mock`: starts the mock and drives it as a client through wizard replies, expiry-and-sent, offline spool, spool flush, cancel (UI and manual inject); every frame goes through the reducer; asserts the full token never appears in UI state.
- Hex/rgb colours: none in `styles.css` (all `var(--...)`).

## NOT verified
- **Nothing has been viewed in a browser.** Layout, focus rings, touch target sizes, ring animation, fonts and contrast are unchecked.
- No component rendering tests; React components only compile and lint.
- Not tested against the real Python bridge (it did not exist); only against the mock. Mic-id handling (`set_config {mic}`) is an assumption (see README).
- Keyboard cancel (Esc/Space, ignored in inputs) and focus-to-CANCEL on countdown are coded, not exercised.
- Not run on a Pi / Chromium kiosk.

## Owner should eyeball
1. Home in each state: ring colour (clay only in countdown/sent, amber only for claps/modifier), numeral size, CANCEL dominance at kiosk resolution.
2. Pill + offline badge together (clay pill and amber badge sit on separate elements).
3. Wizard flow incl. skip, meter, "Linked as ..." text; settings steppers/sliders reachable by touch.
4. Esc/Space cancel during countdown, and that typing a space in a field does not cancel.
5. Unreachable screen: stop the mock and watch retry.
6. Offline font fallback on the Pi.
