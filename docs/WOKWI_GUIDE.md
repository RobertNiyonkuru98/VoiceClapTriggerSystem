# Run the ESP32 clap node in Wokwi (no board, no money)

[Wokwi](https://wokwi.com) simulates an ESP32-S3 in your browser. You will wire two buttons and a
light, then watch the real MTEAS clap detector count your "claps", count down and raise an alert.

**What is not real here.** Wokwi does not simulate I2S (the microphone's connection) on the ESP32-S3
([Wokwi's ESP32 page](https://docs.wokwi.com/guides/esp32), checked 2026-12-29). So a **CLAP button**
stands in for the INMP441 microphone. Wi-Fi and the server are not used: nothing is sent to anyone.

**Cost.** Everything below is on Wokwi's free "Community" plan (unlimited simulations, public
projects only: [pricing](https://wokwi.com/pricing)). Both ways were tried on 2026-12-29 without even
signing in. **If you sign in and press Save, the project is public**: never paste a password, Wi-Fi
name or device token into it.

This is a different exercise from [the TinkerCAD guide](../hardware/tinkercad/GUIDE.md) (Arduino Uno,
buttons only). The habits are the same: a button joins a pin to GND so **pressed reads LOW**, an LED
always has a resistor, and you stop the simulation before changing a wire.

## 1. The wiring

![Wiring: CLAP button on pin 9, STOP button on pin 7, red LED on pin 8 through 220 ohm, all back to GND](img/wokwi_wiring.svg)

| ESP32-S3 pin | Goes to | Extra part | Direction | On a real board |
|---|---|---|---|---|
| 9 | CLAP button, other side to GND | none | input, pull-up | not there: the microphone does this |
| 7 | STOP button, other side to GND | none | input, pull-up | the CANCEL button |
| 8 | 220 Ω resistor → red LED anode (A); cathode (C) to GND | 220 Ω | output | the alert LED |

You do not have to draw this by hand: `diagram.json` below places and wires everything.

## 2. Way A: paste the code (start here)

Files you need from this repository (open each on GitHub and use the **Copy** or **Download** button):

- `firmware/wokwi/sketch.ino`
- `firmware/wokwi/diagram.json`
- `firmware/core/mteas_core.h` and `firmware/core/mteas_core.c` (download these two)

Steps:

1. Open <https://wokwi.com/projects/new/esp32-s3>.
2. Click the `sketch.ino` tab, select everything (Ctrl+A), paste our `sketch.ino`.
3. Click the `diagram.json` tab, select everything, paste our `diagram.json`.
   **Check:** two buttons, a resistor and a red LED appear, with coloured wires.
4. Click the small ▼ arrow to the right of the tabs → **Upload file(s)...** → choose `mteas_core.h`
   and `mteas_core.c`. **Check:** two new tabs with those names.
5. Press the green ▶ button. The first build can take a minute.
   **Check:** the text panel under the board says `ready: press CLAP 2+ times ...`.

## 3. Play

Click once on the empty part of the drawing so it receives the keyboard. Press **c** (or click CLAP)
for each clap: short presses, about half a second apart, all within 5 seconds.

| Do | You should see |
|---|---|
| c, c, then wait | `2 claps -> health emergency in 8 s`, LED on, `7... 6...`, then `ALERT: health` |
| c, c, c, then wait | the same for `fire` |
| c, c, c, c | `danger` |
| c once, wait 5 s | `only 1 clap(s), need 2 - back to idle` |
| c, c, wait for the countdown, then **s** | `CANCELLED`, LED off |

The countdown starts only when the 5 second window ends, not at your second clap.

## 4. Way B: run the real ESP-IDF firmware

Way A is an Arduino sketch that uses the same detector. This way runs
`firmware/esp32_clap/main/main.c` itself, built by GitHub with Espressif's official tools, with only
the microphone replaced by the CLAP button.

1. On GitHub: **Actions → ci** → a recent green run → **Artifacts** → download `mteas-clap-wokwi`
   (you must be signed in to GitHub). Unzip it: you get `mteas_clap_sim.bin`.
2. Open a new ESP32-S3 project as above and paste `diagram.json` only.
3. Click inside the code editor, press **F1**, choose **Upload Firmware and Start Simulation…**, and
   pick `mteas_clap_sim.bin` ([documented here](https://docs.wokwi.com/guides/esp32)).
4. **Check:** the log says `SIMULATOR build` and then `ready: clap 2+ times`. Play as in part 3.

Differences you will see: log lines start with codes such as `[0;32mI` (colour codes), and the STOP
button is called CANCEL in the messages.

**Never flash `mteas_clap_sim.bin` to a real device: it has no microphone.**

## 5. If something is wrong

| You see | Likely cause |
|---|---|
| `mteas_core.h: No such file or directory` | step 4 of Way A was skipped |
| Keys do nothing | click the drawing first |
| Only one clap counted | presses too close together (under a quarter of a second they merge) |
| No text at all | the two `$serialMonitor` lines are missing from `diagram.json` |
| Build waits or fails on Wokwi's side | free builds share Wokwi's servers: try again |

## 6. What is left out

`firmware/wokwi/wokwi.toml` is for "Wokwi for VS Code", which the pricing page lists under a paid
plan; you do not need it. A simulation does not prove the real microphone, the I2S wiring, noise
behaviour or timing on a real board. None of this has been tried on hardware.
