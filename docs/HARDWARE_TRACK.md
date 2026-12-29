# MTEAS Hardware Track — build guide

A step-by-step path from "simulated in a browser" to "a real wall device that triggers the
MTEAS backend". Do the stages **in order**; each one works on its own and teaches the next.

> **Honesty note:** the code in stages HW-0 and HW-1 follows the project's existing, tested
> logic, but I have **not run it on real hardware**. Treat it as a starting point; tell me what
> breaks and we fix it together. Part numbers and pin choices are suggestions — check the
> datasheet of the exact board you buy before powering anything.

---

## 0. What the device must do (from the SRS)

```
 always-listening mic
   -> keyword ("jesus")            [Pi / laptop only: speech recognition]
   -> N claps in a time window     [all stages]
   -> optional modifier word       [Pi / laptop only]
   -> countdown (CANCEL button)    [all stages]
   -> HTTPS POST /api/dispatch     [Pi, ESP32 with WiFi]
```

Keyword/modifier recognition needs real speech recognition, which a microcontroller cannot do
well. So the plan is:

| Stage | Hardware | Language | What it proves |
|---|---|---|---|
| **HW-0** | Arduino Uno in TinkerCAD (simulated) | C/C++ | clap-pattern + countdown + cancel logic |
| **HW-1** | Raspberry Pi (the real "wall device") | Python | the **full** trigger chain + backend POST |
| **HW-2** | ESP32-S3 + I2S mic | C (ESP-IDF) | embedded clap detector over WiFi |
| **HW-3** | Custom PCB (KiCad) | — | a manufacturable board |

## The contract every device must follow

The backend only needs this (see `backend/routes/dispatch.py`):

```http
POST {backend_url}/api/dispatch
Content-Type: application/json

{
  "keyword": "jesus",
  "clap_count": 2,
  "category": "fire",            // fire | health | danger | police
  "modifier_phrase": "fire",     // optional
  "outcome": "activated",        // or "cancelled"
  "dispatch_text": "Fire reported at ...",
  "device_id": "dev_xxxxxxxxxxxx" // the household's device_token
}
```

* `device_id` **must** be a real `device_token` (create a household in the admin portal or via
  `/signup/household`). Unknown tokens get **HTTP 401**.
* Local testing only: start the backend with `MTEAS_ALLOW_UNREGISTERED_DEVICES=1` to allow any id.
* Limit: 30 requests/min per IP (HTTP 429 beyond that).
* Default category map (same as the desktop app): 2 claps → health, 3 → fire, 4 → danger.

Test your device without hardware first:
```bash
curl -X POST http://localhost:8000/api/dispatch -H 'content-type: application/json' \
  -d '{"keyword":"jesus","clap_count":2,"category":"fire","outcome":"activated","device_id":"dev_kigali_123"}'
```

---

## HW-0 — TinkerCAD Arduino (no purchase needed)

**Goal:** learn the clap-pattern state machine in C before touching real audio.

> **Start here instead:** `hardware/tinkercad/GUIDE.md` builds today's button device (HELP, service buttons,
> STOP, countdown, lights, buzzer) wire by wire. The clap exercise below is older and optional; it uses
> different pins.

### Setup (tinkercad.com → Circuits → Create → Circuit)
1. Add an **Arduino Uno R3**.
2. **Microphone caveat:** I don't believe TinkerCAD has a real microphone/sound-sensor part.
   Check the component panel by searching "sound" / "microphone". If there is none, use a
   **potentiometer** on `A0` as a fake "loudness" knob (turn it up fast = clap), or a
   **pushbutton** on `D3` as a "clap button". The logic below works with either.
3. Add: red LED + 220 Ω on `D8` (alert), yellow LED + 220 Ω on `D9` (listening),
   piezo buzzer on `D10`, **cancel** pushbutton on `D2` (other leg to GND, we use `INPUT_PULLUP`).
4. Open the **Code** tab → **Text** and paste:

```cpp
// MTEAS HW-0: clap pattern -> countdown -> alert, with CANCEL.
const int MIC_PIN = A0;          // pot or sound sensor
const int CANCEL_PIN = 2;
const int LED_LISTEN = 9, LED_ALERT = 8, BUZZER = 10;

const int  THRESHOLD   = 600;    // 0..1023, raise/lower to taste
const int  NEEDED_CLAPS = 2;
const unsigned long CLAP_GAP_MS   = 120;   // ignore echoes right after a clap
const unsigned long CLAP_WINDOW_MS = 2500; // all claps must land inside this
const int  COUNTDOWN_S = 8;

enum State { IDLE, COLLECTING, COUNTDOWN, ALERT_SENT };
State state = IDLE;
int claps = 0;
unsigned long windowStart = 0, lastClap = 0, cdStart = 0;

void setup() {
  pinMode(CANCEL_PIN, INPUT_PULLUP);
  pinMode(LED_LISTEN, OUTPUT); pinMode(LED_ALERT, OUTPUT); pinMode(BUZZER, OUTPUT);
  Serial.begin(9600);
  Serial.println("MTEAS HW-0 ready");
}

bool clapHeard() {                       // rising edge above threshold + refractory time
  static bool above = false;
  bool now = analogRead(MIC_PIN) > THRESHOLD;
  bool hit = now && !above && (millis() - lastClap > CLAP_GAP_MS);
  above = now;
  if (hit) lastClap = millis();
  return hit;
}

void loop() {
  unsigned long t = millis();
  digitalWrite(LED_LISTEN, state == IDLE || state == COLLECTING);

  switch (state) {
    case IDLE:
      if (clapHeard()) { claps = 1; windowStart = t; state = COLLECTING; Serial.println("clap 1"); }
      break;

    case COLLECTING:
      if (clapHeard()) { claps++; Serial.print("clap "); Serial.println(claps); }
      if (t - windowStart > CLAP_WINDOW_MS) {
        if (claps == NEEDED_CLAPS) { cdStart = t; state = COUNTDOWN; Serial.println("COUNTDOWN"); }
        else { Serial.print("pattern mismatch, got "); Serial.println(claps); state = IDLE; }
      }
      break;

    case COUNTDOWN: {
      int left = COUNTDOWN_S - (t - cdStart) / 1000;
      if (digitalRead(CANCEL_PIN) == LOW) {            // pressed
        Serial.println("CANCELLED"); noTone(BUZZER); state = IDLE; break;
      }
      tone(BUZZER, 1000, 50);                           // beep each loop slice
      digitalWrite(LED_ALERT, (t / 250) % 2);           // blink
      if (left <= 0) { state = ALERT_SENT; }
      break;
    }

    case ALERT_SENT:
      digitalWrite(LED_ALERT, HIGH);
      Serial.println("ALERT -> would POST /api/dispatch here");
      delay(3000);
      digitalWrite(LED_ALERT, LOW); state = IDLE;
      break;
  }
}
```
5. **Start Simulation**, open the Serial Monitor, turn the pot up twice quickly. You should see
   `clap 1`, `clap 2`, `COUNTDOWN`, then `ALERT`. Press the button during the countdown → `CANCELLED`.

**Bring-up test (do this BEFORE the full sketch):** it proves every wire. Expect: both LEDs flash, the buzzer beeps,
the Serial Monitor prints the pot value (0-1023, turn the knob) and the button state (1 idle, 0 pressed).
```cpp
void setup() {
  pinMode(8, OUTPUT); pinMode(9, OUTPUT); pinMode(10, OUTPUT); pinMode(2, INPUT_PULLUP);
  Serial.begin(9600);
  digitalWrite(9, HIGH); delay(400); digitalWrite(9, LOW);     // yellow
  digitalWrite(8, HIGH); delay(400); digitalWrite(8, LOW);     // red
  tone(10, 1000, 200); delay(300);                              // buzzer
}
void loop() {
  Serial.print("pot="); Serial.print(analogRead(A0));
  Serial.print(" button="); Serial.println(digitalRead(2));
  delay(200);
}
```
If the pot value does not change when you turn the knob, check it has 5V on one outer pin, GND on the other, and the middle pin on A0.
In the full sketch the red LED only lights during the countdown, so seeing only the yellow LED is normal until two claps are detected.

**Exercises (do these, they are the real learning):**
* Make the number of claps select the category (1 = danger, 2 = health, 3 = fire) and print it.
* Replace `delay(3000)` with a non-blocking timer.
* Change the threshold detection to use a moving average of the last 8 samples. Why does it help?

**Done when:** pattern, mismatch, countdown, and cancel all behave correctly in the simulator.

---

## HW-1 — Raspberry Pi wall node (the real IoT device)

This reuses the project's `mteas/` engine (state machine, clap detector, keyword detector,
modifier processor) on a headless Pi. **This is the SRS "IoT wall device".**

### Parts (≈ US$80–120)
| Part | Notes |
|---|---|
| Raspberry Pi 4 or 5 (2 GB+) or Pi Zero 2 W | Zero 2 W works but is slower for speech |
| microSD 16 GB+, 5 V power supply | official PSU recommended |
| USB microphone **or** I2S MEMS mic | USB mic is the easy start |
| Small speaker (3.5 mm or USB) | for spoken countdown (TTS) |
| 1 momentary pushbutton + 2 jumper wires | **CANCEL** on a GPIO pin |
| optional: red LED + 330 Ω | visual alert |

### Steps
1. **Flash the OS:** use *Raspberry Pi Imager* → "Raspberry Pi OS Lite (64-bit)". In the
   imager's settings set hostname (`mteas-wall`), enable SSH, set WiFi, set a user/password.
2. **SSH in:** `ssh <user>@mteas-wall.local`
3. **Test the mic:**
   ```bash
   arecord -l                         # find your mic's card number
   arecord -D plughw:1,0 -f cd -d 5 test.wav && aplay test.wav
   ```
   If you can hear yourself, the audio path works.
4. **Install & get the code:**
   ```bash
   sudo apt update && sudo apt install -y python3-venv python3-pip portaudio19-dev flac espeak-ng git
   git clone https://github.com/RobertNiyonkuru98/VoiceClapTriggerSystem.git && cd VoiceClapTriggerSystem
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements-pi.txt
   python scripts/get_speech_model.py            # offline speech model, about 40 MB, once
   python -m unittest discover -s tests          # engine + listener + client tests should pass on the Pi too
   ```
5. **Create a household** in the admin portal and copy its `device_token`.
6. **Try it without a mic first** (checks the wiring to the backend):
   ```bash
   python -m pi.node --simulate --no-gpio --countdown 3 \
       --backend-url https://YOUR-BACKEND --device-token dev_xxx
   ```
   You should see `ALERT fire` then `backend: delivered (event #N)`, and the alert in the responder UI.
7. **Run it for real** (always listening):
   ```bash
   python -m pi.node --backend-url https://YOUR-BACKEND --device-token dev_xxx --cancel-pin 17 --led-pin 27
   ```
   * Wire the **CANCEL** button between GPIO 17 and GND; an optional LED + 330 Ω from GPIO 27 to GND
     lights during the countdown. Over SSH you can also press **Enter** to cancel.
   * Optional buttons, each between the pin and GND (BCM numbers, off unless given):

     | Option | Suggested pin | What it does |
     |---|---|---|
     | `--help-pin 23` | GPIO 23 | HELP. A press starts the countdown. In practice mode, holding it 2 s is real. |
     | `--silent-pin 22` | GPIO 22 (header pin 15; GND pin 14) | **Silent help**: must be held 1.5 s; no sound for that alert. Mount it low for a foot, or at elbow height. In practice mode, holding on to 3 s is real. |

     The silent button has the same countdown and is cancelled by the same CANCEL button. A button that
     can be trodden on needs a guard ring or recess. Neither button has been tried on a real board.
   * Options: `--no-gpio`, `--no-voice`, `--countdown N`, `--spool FILE`, `--config FILE`;
     env vars `MTEAS_BACKEND_URL` / `MTEAS_DEVICE_TOKEN` also work.
   * **If WiFi drops**, an activated alert is retried 3 times, then saved to `mteas_spool.jsonl`
     (with its original timestamp) and re-sent automatically every 30 s. A wrong token (401) is
     reported at once and not retried, but an activated alert is still kept in the spool and re-sent
     every 30 s (so fixing the token or re-registering the household delivers it). Only payloads the
     backend calls invalid (400/422) are dropped. The spool keeps at most 200 alerts (oldest dropped,
     logged); unreadable lines are moved to `mteas_spool.jsonl.corrupt`. If the node is stopped
     (SIGTERM) during a countdown, that alert is sent immediately rather than lost.
8. **Run it at boot** (systemd):
   ```ini
   # /etc/systemd/system/mteas.service
   [Unit]
   Description=MTEAS wall node
   After=network-online.target sound.target
   Wants=network-online.target

   [Service]
   User=<your-user>
   WorkingDirectory=/home/<your-user>/VoiceClapTriggerSystem
   Environment=MTEAS_BACKEND_URL=https://YOUR-BACKEND
   Environment=MTEAS_DEVICE_TOKEN=dev_xxx
   ExecStart=/home/<your-user>/VoiceClapTriggerSystem/.venv/bin/python -m pi.node
   Restart=always
   RestartSec=5

   [Install]
   WantedBy=multi-user.target
   ```
   `sudo systemctl enable --now mteas && journalctl -u mteas -f`
   (Keep the token out of git; consider `systemctl edit mteas` or an `EnvironmentFile=` with mode 600.)

> **Code map:** `pi/node.py` (the service) -> `mteas/listener.py` (mic loop, Qt-free) ->
> `mteas/emergency_system.py` (state machine) and `mteas/backend_client.py` (HTTP + offline spool).
> The desktop GUI still uses its own `ListenerThread`; unifying the two is a possible later refactor.
> The Pi node has **not** been run on real Pi hardware yet - only on Linux with a fake mic and the
> `--simulate` path. Report anything that breaks (audio device names are the usual suspect).

**Gotchas:** speech is offline and needs the model (`python scripts/get_speech_model.py`);
set the mic threshold by calibrating in a quiet room; use `plughw:` device names, not `hw:`.

**Done when:** you say the keyword, clap twice, say "fire", and a responder browser shows the
alert — with no laptop involved.

---

## HW-2 — ESP32-S3 firmware in C (low-level track)

**Goal:** the clap detector running on a microcontroller, sending to the backend over WiFi.
Keyword recognition is *not* attempted here; the ESP32 triggers on claps alone (or forwards
audio to the Pi — advanced).

### Parts (≈ US$15–25)
* ESP32-S3 dev board (DevKitC-1 style)
* **INMP441** I2S MEMS microphone breakout
* pushbutton (cancel), LED + resistor, optional MAX98357A I2S amp + small speaker

### Wiring (suggested pins; any free GPIOs work — keep them consistent with your code)
| INMP441 | ESP32-S3 |
|---|---|
| VDD | 3V3 |
| GND | GND |
| L/R | GND (selects left channel) |
| SCK (BCLK) | GPIO 4 |
| WS (LRCL) | GPIO 5 |
| SD (data) | GPIO 6 |

Cancel button: GPIO 7 → GND (internal pull-up). Alert LED: GPIO 8.

### Steps
0. **Start on your laptop - no board needed.** The detector and the trigger state machine already exist
   as portable C in `firmware/core/` with tests. Read `firmware/README.md`, then run
   `make -C firmware test` and `python -m unittest tests.test_firmware_parity -v`. The parity test proves
   the C code counts claps exactly like the Python detector. Do the exercises in the README before you
   touch hardware.
1. Install **ESP-IDF** v5.x (docs.espressif.com -> ESP-IDF Programming Guide -> Get Started for the
   ESP32-S3). Build and flash the `hello_world` example first, to prove the toolchain.
2. Read the I2S **standard-mode driver** docs (`i2s_std`) and the examples under
   `examples/peripherals/i2s/` in the ESP-IDF tree.
3. Wire the INMP441 as in the table above, then build the app that already exists:
   ```bash
   cd firmware/esp32_clap && idf.py set-target esp32s3 && idf.py build flash monitor
   ```
   It calibrates for 1 s, then logs `clap heard`, `N claps -> <category> emergency in 8 s`, the countdown,
   `CANCELLED` (button on GPIO 7) or `ALERT`. The 24-bit INMP441 samples are shifted `>> 16` to int16.
   If the mic stops responding the countdown still runs (timing becomes approximate) and CANCEL still works;
   a dead mic at boot makes the node log an error and reboot after about 50 failed reads.
   **`esp32_clap/main/main.c` has not been compiled on real ESP-IDF yet** (only syntax-checked against
   stubs) - expect small fixes; report the compiler output and we fix it together.
4. **Stage 2 (next):** Wi-Fi + HTTPS `POST /api/dispatch` with `esp_http_client` (use the certificate
   bundle), the JSON contract above, and a 60 s heartbeat. Keep the `device_token` and Wi-Fi credentials
   in NVS or `menuconfig`, **not** in source. Ask me to write it once stage 1 works on your bench.
5. FreeRTOS layout once networking exists: one task for I2S capture/detection, one for networking, a
   queue between them (the state machine never blocks on the network).

**Done when:** two claps → countdown LED/beep → cancel works → event appears in the responder UI.

---

## HW-3 — Custom PCB (KiCad), stretch goal

Design a board around what you proved in HW-2:

* ESP32-S3-WROOM-1 module + USB-C (programming/power)
* INMP441 mic footprint, MAX98357A amp, cancel button, status LEDs
* Power: LiPo + TP4056 charger **with protection** (DW01 + FS8205 or an integrated charger/
  protection part) and a 3.3 V LDO/buck rated for ESP32 WiFi bursts (≥ 500 mA)
* **4G/SMS fallback (SIM7600 etc.)** is possible but has ~2 A current peaks and needs its own
  power design, antenna and carrier SIM. Do it as a *second* revision, not the first.

Workflow: schematic → ERC → footprints → layout → DRC → Gerbers → order a small batch
(JLCPCB/PCBWay). Order **5 boards**, expect to find at least one mistake, and plan a rev B.

---

## Reading list (search these titles — I'm not pasting URLs I can't verify)

* **Arduino:** the official "Arduino Language Reference" and the `analogRead`, `millis`
  and "Blink Without Delay" tutorials (arduino.cc) — the last one is the key idea behind HW-0.
* **TinkerCAD:** Autodesk's "Tinkercad Circuits" getting-started lessons.
* **Raspberry Pi:** raspberrypi.com → Documentation → "Getting started" and the `gpiozero` docs.
* **Audio on Linux:** ALSA basics (`arecord`/`aplay`), and the PyAudio documentation.
* **ESP32-S3:** Espressif "ESP-IDF Programming Guide" (I2S, FreeRTOS, `esp_http_client`, NVS).
* **Embedded C:** *Making Embedded Systems* by Elecia White (book) — best single book for this track.
* **Signal basics:** search "RMS energy onset detection claps" for the idea behind the detector.
* **KiCad:** KiCad's official "Getting Started in KiCad" guide, then Phil's Lab on YouTube
  (ESP32 / STM32 board-design series).

## Progress checklist

- [ ] HW-0: simulator prints clap 1/2, COUNTDOWN, ALERT; CANCEL works
- [ ] HW-0 exercise: clap count → category
- [ ] HW-1: Pi boots, mic records, engine tests pass on the Pi
- [ ] HW-1: `python -m pi.node --simulate` delivers an alert to the responder UI
- [ ] HW-1: real mic run: keyword + claps + modifier triggers the alert
- [ ] HW-1: runs at boot via systemd
- [ ] HW-2: `make -C firmware test` and the parity test pass on your laptop; README exercises done
- [ ] HW-2: ESP32 `hello_world` flashed; `esp32_clap` builds; claps log as expected
- [ ] HW-2 stage 2: POST to backend + heartbeat works
- [ ] HW-3: schematic passes ERC; board passes DRC; Gerbers exported

When you finish or get stuck on any item, tell me which one and paste what you see.

## Run the node with a REAL microphone (Windows, no `--simulate`)

`--simulate` has no microphone: the device screen shows the chip **"Simulated (no mic)"** and the level meter stays empty.
To hear real sound and speech:

1. **Python 3.11 - 3.13, 64-bit** (the normal build, not the free-threaded "3.13t"). In PowerShell, from the repo root:
   ```powershell
   .\.venv\Scripts\python.exe -m pip install pyaudio vosk websockets pyttsx3   # pip wheels; no compiler needed on Windows
   .\.venv\Scripts\python.exe scripts\get_speech_model.py                      # offline speech model, about 40 MB, once
   # (requirements-pi.txt also lists gpiozero: Raspberry Pi only, skip it on Windows and pass --no-gpio)
   ```
2. **Check the microphone first** (list inputs, then a 5 s live level bar):
   ```powershell
   python scripts/mic_check.py            # lists devices, asks for an index
   python scripts/mic_check.py 1          # or test index 1 directly (--default = system default)
   ```
   Speak or clap: the `####` bar must move. Note the index of the right microphone.
3. **Start the node without `--simulate`:**
   ```powershell
   python -m pi.node --ui-port 8770 --no-gpio --backend-url https://YOUR-BACKEND --device-token YOUR_TOKEN
   ```
4. Open the device screen (`npm run dev`, http://127.0.0.1:5174). In the setup wizard (step 2) pick the microphone from the
   list (the same index `mic_check.py` printed) and press **Calibrate**; or leave "System default".
5. Press **Start listening**. The chip must say **Mic live - <name>**; the level bar moves with sound and the word
   switches between **Quiet** and **Hearing sound**. Say the keyword: **Heard "..." matched / not matched** appears.

Notes
- Speech is recognised **on this machine** (Vosk, model in `models/`); no audio is sent anywhere. If the package
  or the model is missing, or the keyword is not an English word the model knows, the chip says **Voice triggers off**,
  the microphone is not used and HELP still works. Nothing falls back to Google.
- Google recognition is used only if you choose engine `google` in Settings: everything heard while listening is
  then sent to Google.
- While a phrase is being recognised no audio is read, so the bar pauses briefly; the screen then says
  **Recognising speech...** / **Waiting for audio**. That is expected.
- Audio is not recorded or stored by this feature; only a 0..1 level and the recognised text reach the (local) screen.

### Troubleshooting

| Symptom | What to do |
|---|---|
| Wizard lists **no devices** / `mic_check.py` says "No input devices found" | Plug in or enable a microphone (Settings > System > Sound > Input). WSL has no audio: use Windows Python. |
| Chip says **Mic unavailable** or `Listener error: ... Invalid input device` | Wrong index. Run `mic_check.py --list`, pick an input index, re-select it in the wizard / Settings. |
| `Permission denied` / `mic_check.py` opens but shows **no signal** | Windows Settings > Privacy & security > **Microphone**: turn on *Microphone access*, *Let apps access your microphone* and *Let desktop apps access your microphone*. Close Teams/Zoom/OBS that may hold the device. |
| Bar moves but it is the **wrong microphone** (e.g. a webcam or virtual device) | Select the intended index in the wizard, or change the Windows default input device. |
| Bar always **Quiet** / claps never register | The clap **threshold is too high** (marked as a line on the bar). Move closer, raise the input volume, then run **Calibrate** in a quiet room; or lower the threshold in Settings. |
| Chip says **Voice triggers off** | Run `scripts/get_speech_model.py` and `pip install vosk`, or pick another keyword; the chip text says which. Then press **Start listening**. |
| Bar moves, **Heard** stays empty | Speech too short, quiet or unclear, or (offline) none of the expected words. Check the node log for `Listener error`. |
| Chip says **Simulated (no mic)** | The node was started with `--simulate`. Restart without it. |
