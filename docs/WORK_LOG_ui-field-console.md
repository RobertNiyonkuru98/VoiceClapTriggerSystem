# Work log: ui-field-console (token sweep + admin Overview)

Branch `feat/ui-field-console`. Presentational only; no logic, API or contract changes.

## Done in this pass
- **Token sweep:** every hardcoded hex/rgba colour in Settings, SystemLogs, Households, AlertLogs, both layouts, ResponderProfile, ToastProvider, Login, Signup and HouseholdSignup now uses a token.
- **New derived tokens** (in the `:root` token block of `index.css`, built with `color-mix` from the locked colours): `--color-accent-wash`, `--color-accent-line`, `--color-action-tint`, `--color-action-line`, `--color-amber-wash`, `--color-amber-deep`, `--color-tint`, `--color-scrim`. No new base colours.
- **Role and severity colours:** admin = amber, police = deeper amber, health = action, fire = clay; log severities INFO = action, WARN = amber, ERROR = clay; toast info = muted.
- **Admin Overview:** eyebrow + serif title, a facts strip replaces the four metric cards (pending shows amber when above 0), trend chart and workload table kept (workload now ends with "End of · N of N"), map is a framed card, and the incident context opens as a 320 px slide-over with a close button. Data and endpoints unchanged.
- Removed unused `frontend/src/App.css` (nothing imported it).

## Left as is on purpose
- `BaseMap.jsx` and `LiveFeed.jsx` still have raw `rgba()` shadows/overlays.

## Verified
- `npm ci`, `npm run lint` (only the 3 pre-existing warnings) and `npm run build` pass, built from a scratch copy because the repo `node_modules` is Windows-only.
- NOT verified visually: no browser tool was available. Please look at Overview, Settings, Households, System Logs and the toasts at 1024 and 390 px, and click a map pin to open the drawer.
