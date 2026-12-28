# Work log: the conversation (feat/conversation)

## What
- After an alert is delivered the device asks "Is anyone hurt?" then "What is happening? Fire, medical, or
  danger?", spoken and as large icon buttons. Each is asked, repeated once, then recorded as "no answer".
  Code: `mteas/conversation.py`; words in `mteas/messages.py` and `device/src/lib/alertText.js`.
- The alert is sent first; nothing in the conversation can delay, change or cancel it.
- Status speech interrupts a question, which is asked again afterwards.
- Own voice: the listener waits until speech has finished, drops any window it spoke into, and in an answer
  window never feeds the engine. A phrase matching two answers (such as the question itself) is ignored.
- Quiet mode: a button on the device (countdown and open alert) and a "Quiet alerts" setting. No speech, no
  listening while the alert is open; questions stay on screen. The button applies to the current alert only.
- Backend: `POST /api/devices/alerts/{id}/answers` (device token, own household, rate limit
  `MTEAS_RL_ANSWERS`, default 30/min). The first real answer stays; only "no answer" can be replaced.
  Migration 0004. The status GET now returns `answers`; a device asks nothing if that key is missing
  (older backend).
- A "fire" or "medical" answer also shows and alarms the incident to that service. The category is unchanged.
- Responder screen: "Hurt: yes", "Says: fire", "No answer" in the queue and incident; the raw
  `dispatch_text` block is gone from "Alert details".

## Decision to review: how an added service accepts
With one shared acceptance, Fire accepting a police alert would have stopped Police's alarm and escalation.
So the added service accepts for itself (`also_responder_name`), beside the original one. It cannot resolve
or mark a false alarm; the original service (or an admin) closes the incident. If the added service accepts
first, the device says "A Fire responder accepted. Help is on the way." while the original service still
shows the incident as waiting. An alert with no category has no original service, so the named service
handles it normally.

## Speech recognition and privacy
Superseded: speech is now offline by default, see `WORK_LOG_offline-speech.md`.

The listener uses Google's web speech API (`SpeechRecognition.recognize_google`). **Audio leaves the
machine**: every keyword window while listening (not only windows with the keyword), the category window
and now the answer windows. The `engine = vosk` setting does **not** change this: the listener never uses it.
Quiet mode records and sends nothing while an alert is open.

## Verified
- `pytest backend_tests`: 98 passed on a throwaway Postgres 16.
- `python -m unittest discover -s tests`: 160 run, OK (2 skipped). `ruff --select E9,F63,F7,F82`: clean.
- `device/`: lint, `npm test` (36), build, `check:mock`. `frontend/`: lint (3 warnings, already there), build.
- `scripts/safety_loop_smoke.py`, extended (real backend and headless node): all 10 scenarios passed,
  including answers, fire added while police keeps it, "no answer", and quiet mode. The script's speech
  capture was also fixed: it patched only the silent voice, which `--ui-port` does not use.
- Browser: fire responder view (accept, no resolve) and the device question card with quiet on (mock engine).

## Not verified / limits
- No real microphone or speaker: recognition of short words like "no", the echo guard and cutting a sentence
  when quiet is pressed (pyttsx3 word callback) are untested on hardware.
- While a question is open for an answer, the keyword is not listened for; HELP still works.
- The added service gets no escalation. The admin pages do not show answers.
- "Hurt: yes" alone does not alert Health; only the "medical" answer does.
- The PyQt fallback (`gui/`) asks no questions.
- Not run on Render, Vercel or a Pi. Migration 0004 runs at backend start.
