#!/usr/bin/env bash
# Full-screen Chromium on the Pi desktop session. Waits for the UI server, then opens it.
set -u
URL="${MTEAS_UI_URL:-http://127.0.0.1:8780/}"
for _ in $(seq 1 60); do
  curl -fs -o /dev/null "$URL" && break
  sleep 1
done
BROWSER="$(command -v chromium-browser || command -v chromium || true)"
[ -n "$BROWSER" ] || { echo "Chromium not found (sudo apt install chromium-browser)" >&2; exit 1; }
exec "$BROWSER" --kiosk --noerrdialogs --disable-infobars --incognito --no-first-run \
  --check-for-update-interval=31536000 "$URL"
