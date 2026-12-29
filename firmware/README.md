# MTEAS firmware (C)

```
firmware/
  core/mteas_core.[ch]   portable C99: clap detector + trigger state machine (no heap, no OS)
  tests/test_core.c      plain-C tests (run on your laptop)
  esp32_clap/            ESP-IDF app that wraps the core (INMP441 mic, CANCEL button, LED)
```

## 1. Run the tests on your laptop (no hardware)

```bash
sudo apt install build-essential        # gcc + make  (Windows: use WSL)
make -C firmware test                   # builds with -Werror and ASan/UBSan, runs 54 checks
python -m unittest tests.test_firmware_parity -v   # C vs the Python detector on random data
```

`test_firmware_parity` is the important one: it proves the C port counts claps exactly like
`mteas/clap_detector.py`, so the desktop app, the Pi node and the ESP32 all agree.

## 2. Read the core in this order

1. `mc_block_energy` - loudness of one block of audio.
2. `smoothed` + `mc_detect_claps` - 3-block average, runs above a threshold, merge runs closer than 0.25 s.
3. `mc_suggest_threshold` - threshold from room noise.
4. `mc_fsm_push` - IDLE -> COLLECTING -> COUNTDOWN. Notice the state machine never reads a clock: time
   is "how many blocks have I been fed", which is why it is trivially testable.

Exercises: make the category map configurable; add a minimum-loudness-ratio check to reject a single
door slam; add a "cooldown" after an alert. Write the test first.

## 3. Build for the ESP32-S3 (needs the board)

Install ESP-IDF v5.x (docs.espressif.com -> ESP-IDF Programming Guide -> Get Started), then:

```bash
cd firmware/esp32_clap
idf.py set-target esp32s3
idf.py build flash monitor
```

Wiring and expected log output are in `docs/HARDWARE_TRACK.md` (HW-2) and the header of
`esp32_clap/main/main.c`.

**Status:** the core is tested (C unit tests + parity with Python). CI builds `esp32_clap` with ESP-IDF
v5.3 on every push (job `esp32`); it has **not been run on a real board**. To try it without one, see
`docs/WOKWI_GUIDE.md`. Stage 2 (Wi-Fi + `POST /api/dispatch` with the device token, heartbeat) comes after
stage 1 works on your bench.

## Known limitations of the clap-only design

* No keyword gate: any two loud sounds within 5 s open a countdown. The countdown + CANCEL button is the
  safety net; the Pi node (keyword + claps) is the more robust device.
* The threshold is calibrated once at boot. Recalibrate periodically if the room noise changes.
