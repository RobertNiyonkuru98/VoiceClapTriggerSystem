# MTEAS Home for Android (first version)

The home device as a phone app: HELP and Police / Health / Fire with a 10 second countdown, what
happened to the alert, the two questions, false alarm, and which trusted people say they are coming.
Source: `mobile/`. Built only by GitHub Actions; nothing Android is built on a developer PC.

**It does not listen.** There is no voice word and no claps in this version, and the app asks for no
microphone. It does not use the phone's location.

## Why Capacitor

The device screen (`device/`) is already React. Capacitor wraps a web app in an Android project, so
the app reuses its screens, wording, signs and state reducer unchanged, and only the Python engine's
behaviour had to be written again in JavaScript (`mobile/src/lib/engine.js`). Tauri 2 would add a
Rust toolchain and Android NDK builds for nothing this app needs. Speech, storage, battery, network
and QR scanning are ready-made Capacitor plugins. Requests go through Android's own HTTP
(`CapacitorHttp`), so browser CORS does not apply and no backend change is needed for it.

Minimum Android 8 (API 26). The APK is universal (arm64, armeabi-v7a, x86). Layout was checked in a
desktop browser at 360 x 734, the size a 720 x 1612 phone such as the TECNO Spark 10C gives.

## Get the APK

1. GitHub → **Actions → android** → newest green run.
2. Under **Artifacts** download `mteas-home-apk` (you must be signed in; kept 90 days).
3. Unzip it. You get `mteas-home-debug.apk`. Copy it to the phone (USB cable, or download it in the
   phone's browser).
4. Tap the file. Allow "Install unknown apps" for the app you opened it with. If Play Protect warns,
   choose **Install anyway**, only for a file from this repository's Actions page.

It is a debug build and every run is signed with a new key, so **uninstall the old one before
installing a newer one**, then link the phone again.

## Which server

| Built by | Server | What works |
|---|---|---|
| pull request or push to `dev` | `https://mteas-backend.onrender.com` | See below |
| **Run workflow** with a URL | that URL | Everything the server's version has |

The public server runs `main`, which is older than this app until a release. It takes alerts and
heartbeats and can name the home. It can **not** report that someone accepted, store answers, mark a
false alarm or message trusted people. The app says "This server can not tell this phone when someone
accepts" and offers 112. The free server also sleeps: the first request can take about a minute.

An alert sent to the public server is a real alert on that server.

## Test against your laptop (same Wi-Fi)

Do this after the pull request is merged: **Run workflow** is only offered for workflows on `dev`.

**1. Update the laptop** (PowerShell, in the repository):

```powershell
git checkout dev; git pull
cd frontend; npm install; cd ..          # the QR button needs a new package
powershell -ExecutionPolicy Bypass -File scripts\stop-local.ps1
```

**2. Make sure the Wi-Fi is "Private"** (Settings → Network & internet → Wi-Fi → your network). Use
only a home network you trust: this development server has demo passwords.

**3. Find the laptop's address:** run `ipconfig` and read **IPv4 Address** under *Wireless LAN
adapter Wi-Fi*, for example `192.168.1.20`.

**4. Open the port** (PowerShell **as administrator**, once):

```powershell
New-NetFirewallRule -DisplayName "MTEAS test 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
```

**5. Start the backend so the phone can reach it** (window 1, repository root). `start-local.ps1`
listens on the laptop only, so start the two parts by hand:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

**6. Start the web app** (window 2):

```powershell
cd frontend
$env:VITE_API_URL='http://localhost:8000'; $env:VITE_WS_URL='ws://localhost:8000'
npm run dev
```

**7. Check from the phone:** open `http://192.168.1.20:8000/` in its browser. You should see
`"status":"running"`. If not: same Wi-Fi? firewall rule? network Private? Some routers stop devices
from seeing each other ("AP isolation"); the laptop can then join the phone's hotspot instead.

**8. Build for your laptop:** GitHub → Actions → android → **Run workflow** → `api_url` =
`http://192.168.1.20:8000` (your address). Plain `http` is accepted only for a private address, and
only that build allows it. If the laptop's address changes, build again.

**9. Install, then link:** on the laptop open `http://localhost:5173`, sign in as the administrator,
Households → **QR**. In the phone app choose **Scan QR code** (or type the code; the demo home is
`dev_kigali_123`).

**10. Try it:**

| Do | Expect |
|---|---|
| Settings on the phone ("This phone") → Test the voice | the phone speaks |
| Police → STOP | cancelled, nothing on the responder console |
| Police → wait | "received, waiting"; the alert on the `responder_police` console |
| Accept on the console | "Help is coming", spoken, within about 3 seconds |
| Answer "Is anyone hurt?" | the answer shows on the console |
| This was a false alarm | marked on the console |
| Turn Wi-Fi off, press Fire, wait | "No connection... saved", Call 112 / Text 112 offered |
| Turn Wi-Fi on | the saved alert arrives, once |
| Close the app, wait 4 minutes | Households shows **Device silent** |

**Do not press send or call on 112 while testing.** The buttons only open your dialler or message app.

**11. Afterwards:** stop both windows and remove the rule:
`Remove-NetFirewallRule -DisplayName "MTEAS test 8000"`.

## What it does when things go wrong

- **No connection, or the server is down:** the alert is saved on the phone first, then sent, and
  retried (2 to 15 seconds apart) until the server takes it. The same alert id is reused, so it can
  not arrive twice. **Retrying happens only while the app is open**; after a restart it continues.
- **Wrong or removed device code:** the alert is kept and the screen says the code is not accepted.
  Unlinking deletes unsent alerts, after saying so.
- **112:** Call and Text appear when an alert is waiting, failed or unanswered, or the phone or server
  is offline. Nothing opens unless tapped. The app has no permission to call or send by itself.
- **Battery** at 20% or less and not charging, and **no internet**, are shown and spoken once.
- **Heartbeat:** every minute while the app is open. After 3 minutes without one the administrator
  sees **Device silent**. The phone shows when the server last heard it ("This phone").

## Privacy

The device code is kept in the app's private storage, excluded from Android backup and phone-to-phone
transfer, and Capacitor's logging is off so it is not written to the system log. It is not encrypted
beyond Android's own storage encryption. It is never put in the repository or in the APK. The saved
alert queue does not contain it. The QR code on the admin page is drawn in the browser.

## Limits

- No voice word, no claps, no live listening, no choosing of trusted people (use the home device).
- Not a background service. A locked or swiped-away app sends nothing and receives nothing. The screen
  is kept on while the app is open, so leave it on a charger. Phone makers (TECNO among them) may
  close apps to save battery.
- Closing the app during the 10 second countdown sends nothing.
- English only. Spoken lines need a text-to-speech voice on the phone; some phones have none set up.
- QR scanning uses Google Play services and may need one download first.

## Not tried on a real phone

The automated checks are unit tests of the engine, and an emulator (Android 13, 720 x 1612) that
installs a test build pointed at a stand-in server, links it by typing a code, presses HELP, sees
"Help is coming" and reopens the app. Nobody has yet tried on a real phone: installing on the
TECNO, spoken lines, QR scanning, the call and text buttons, locking the screen during a countdown or
with a saved alert, battery and network warnings, a full day of heartbeats, or a laptop on real Wi-Fi.
