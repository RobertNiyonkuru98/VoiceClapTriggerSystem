# Work log: offline speech (feat/offline-speech)

## What
- Speech is recognised on the machine (Vosk, `vosk-model-small-en-us-0.15`): keyword, category, the answers
  after an alert, the Pi node and the PyQt app. New code: `mteas/speech.py`.
- Google is used only if a person selects engine `google` (`online_speech_opt_in` is set with it). Saved
  profiles that hold the old default `google` now run offline.
- No fallback: no package, no model, or a keyword the model does not know means voice triggers are off, the
  microphone is not opened, and the log, the screen (chip **Voice triggers off**) and the voice say so. HELP
  works. The PyQt app had no HELP button; it has one now.
- Category words the model does not know are warned about.
- Answer windows use a constrained grammar (with `[unk]`). The keyword and category windows do not: there a
  grammar made other words sound like the expected ones.
- Microphone overflow while recognising is no longer an error.

## What you run (Windows PowerShell)
After merging the PR:
```powershell
cd "C:\Users\Richter Richard NAHO\TonyRobert98\VoiceClapTriggerSystem"
git checkout dev
git pull
.\.venv\Scripts\python.exe -m pip install -r requirements-gui.txt
.\.venv\Scripts\python.exe scripts\get_speech_model.py
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m gui.app
```
Device node and screen instead of the PyQt app (two windows):
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-pi.txt   # if gpiozero fails: pip install pyaudio vosk websockets pyttsx3
.\.venv\Scripts\python.exe -m pi.node --ui-port 8770 --no-gpio --backend-url https://YOUR-BACKEND --device-token YOUR_TOKEN
```
```powershell
cd device
npm ci
npm run dev        # http://127.0.0.1:5174  (a built kiosk needs: npm run build)
```
Then say the keyword, clap twice, say "fire", and press CANCEL.

On the Raspberry Pi: `pip install -r requirements-pi.txt` then `python scripts/get_speech_model.py`.

## Verified
- Windows, Python 3.13.7, fresh venv: `vosk` 0.3.45 (`py3-none-win_amd64` wheel) installs and imports, the
  model script downloads and installs, the model loads in 0.6 s, 3.6 s of audio is recognised in 0.6 s.
  PyPI also has aarch64 and armv7l wheels for the Pi (not tried on a Pi). The free-threaded `3.13t` build was
  not tried.
- Model SHA-256 is pinned; it equals the one the Arch User Repository pins.
- `unittest`: 171 OK on Linux (Python 3.12, with and without vosk) and on Windows 3.13 (5 skipped). `ruff`
  clean. `device/`: lint, 36 tests, build. `backend/` untouched, `pytest backend_tests` not run.
- PyQt (offscreen) and `pi.node` with no model: both report it; HELP starts the countdown.

## Recognition results (synthetic speech, NOT a microphone)
Windows SAPI voices David, Zira and Hazel at three speeds, 44.1 kHz, run through the Listener's recognition
function. Noisy = white noise at 10 dB SNR. Quiet = 8% volume plus faint noise. "False" counts unrelated
speech (including near words such as "health", "held", "cheese sandwich").

| | clean | noisy | quiet |
|---|---|---|---|
| keyword "help": heard / false | 45/45, 0/252 | 39/45, 2/252 ("held") | 41/45, 0/252 |
| keyword "jesus": heard / false | 27/27, 0/252 | 24/27, 0/252 | 27/27, 0/252 |
| category: right / wrong / false | 102/108, 0, 6/84 | 92/108, 0, 8/84 | 90/108, 0, 4/84 |
| "hurt" answer: right / false | 54/54, 2/84 | 54/54, 5/84 | 54/54, 6/84 |
| fire/medical/danger answer: right / false | 81/81, 3/84 | 81/81, 3/84 | 81/81, 3/84 |

Rejected designs, same audio:
- Grammar for the keyword "help": 40-56/252 false triggers ("health", "held", "hell", "yelp").
- Grammar for the category: noisy 6 wrong categories and 23/84 false.

`run_cycle` with WAV audio and generated claps: "help" + claps + "there is a fire" reached the countdown with
category fire; "health" did not trigger.

## Not verified / limits
- No real microphone, human voice, room echo, TV or accent. Expect worse than the table; try it in the room.
- The keyword is heard in fixed 4.5 s windows, so a word on the boundary can be missed (as before).
- Vosk on a Raspberry Pi: speed and memory not measured.
- `MTEAS.spec` now bundles vosk and `models/`; the PyInstaller build was not run.
- Audio stays on the machine, but the text recognised in the keyword and category windows of a real alert is
  still sent to the backend with that alert, as before.
- `legacy_voice_assistant/` (the old assistant, not part of MTEAS) still uses Google. Do not run it if that
  matters, or delete it.
