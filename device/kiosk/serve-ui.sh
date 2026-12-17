#!/usr/bin/env bash
# Serve the built device screen (device/dist) on localhost only.
# Build once on any machine:  cd device && npm ci && npm run build   (copy dist/ to the Pi)
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)/dist"
[ -f "$DIR/index.html" ] || { echo "No build at $DIR - run 'npm run build' in device/ first" >&2; exit 1; }
exec python3 -m http.server 8780 --bind 127.0.0.1 --directory "$DIR"
