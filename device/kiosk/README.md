# Pi kiosk (written but NOT yet tried on a real Pi)

Goal: the wall device boots, the engine runs with the local bridge, and the device screen opens full-screen.

1. Build the screen on a laptop: `cd device && npm ci && npm run build`, then copy `device/dist` to the Pi
   (same path inside the repo clone).
2. Engine service: take the `mteas.service` from `docs/HARDWARE_TRACK.md` (HW-1 step 8) and change `ExecStart` to
   `.../python -m pi.node --ui-port 8770` (the bridge listens on 127.0.0.1 only).
3. UI server: copy `mteas-ui.service` to `/etc/systemd/system/`, replace `<your-user>`, then
   `chmod +x device/kiosk/*.sh && sudo systemctl enable --now mteas-ui`.
4. Kiosk browser: it needs the desktop session. Add to `~/.config/autostart/mteas-kiosk.desktop`:
   ```
   [Desktop Entry]
   Type=Application
   Name=MTEAS kiosk
   Exec=/home/<your-user>/VoiceClapTriggerSystem/device/kiosk/start-kiosk.sh
   ```
   (Use Raspberry Pi OS with desktop and auto-login. Lite has no browser.)
5. Check: reboot; the screen should show the Home view with the mic chip "live". Use `?dev=1` only for demos.

Notes: fonts come from Google Fonts, so an offline Pi falls back to system fonts. Hide the mouse cursor with
`unclutter` on a touchscreen. Wizard step 1 needs the backend reachable.
