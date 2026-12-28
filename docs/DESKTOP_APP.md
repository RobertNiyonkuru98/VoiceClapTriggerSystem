# MTEAS desktop app (Windows)

The responder and admin web app (`frontend/`) in its own window, built with Tauri 2.
Source: `desktop/`. The website is built and deployed as before.

## Before it can sign in

The app's pages come from `http://tauri.localhost`, and the backend has to accept that
origin. This repository's backend does by default, but the **public Render backend only
does once a version with that change is deployed** (it deploys from `main`). Until then,
add `http://tauri.localhost` to `MTEAS_CORS_ORIGINS` in the Render dashboard, or the app
shows "Cannot reach the server".

## Download and install

1. On GitHub open **Actions → desktop**, then the newest green run.
2. Under **Artifacts** download `mteas-windows-installer` (you must be signed in; GitHub
   deletes artifacts after 90 days).
3. Unzip it and run `MTEAS_..._x64-setup.exe`. It installs for your user only, with no
   administrator password. If the PC lacks Microsoft's WebView2 runtime (Windows 11 has
   it), the installer downloads it.

**SmartScreen warning.** The installer is not code-signed, so Windows shows "Windows
protected your PC". Choose **More info → Run anyway**, only for a file you downloaded from
this repository's Actions page. There is no auto-update: install a newer one over it.

## Another backend

**Actions → desktop → Run workflow** (offered once the workflow is on the default branch),
and fill in the backend URL (and the WebSocket URL if it differs). The address is fixed
into the app when it is built, and its content security policy allows only that host.
That backend must accept the origin `http://tauri.localhost`.

## Using it

- Alarms ring and Windows notifications appear only while the app is open. It may be
  minimised; closing the window quits it. There is no tray icon and no autostart.
- The alarm may play without a click first, unlike in a browser.
- Map "Directions" links open in your default browser.
- The map needs internet access (Esri and OpenStreetMap tiles).

## What the app is allowed to do

- Connect to the chosen backend and load map tiles. No remote scripts run: Leaflet, which
  the website loads from unpkg.com, is packed into the app.
- Show notifications and open `https://www.google.com/maps/` links. No file, shell or
  window commands are given to the page.

## What is checked, and what is not

Each build installs the app on a GitHub Windows machine and drives it: login page, login,
session after a reload, alarm playing without a click, both maps, a deep link, the content
security policy and the permissions. **The backend's replies are faked** in that test.

Not tested:

- No person has installed or used it.
- A real login, live alerts or any real backend from the app.
- Hearing the alarm, or seeing a notification appear (the test only checks both are accepted).
- The SmartScreen dialog, install without WebView2, upgrade and uninstall.
- CSV export, copy buttons, "Use my location", `tel:` call links, staying logged in after
  the app is closed and reopened, and long unattended or minimised running.
