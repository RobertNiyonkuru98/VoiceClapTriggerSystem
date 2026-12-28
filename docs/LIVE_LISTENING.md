# Live listening (home -> accepting responder)

## Release gate: data-protection check

**Do not release this to real households until this check is done and written down.** It is a
microphone in a home. Open questions, none of them answered in the code:

- [ ] Legal basis and consent under Rwanda's Law No. 058/2021 on personal data and privacy (or the law
      where it is used): registration duties, transfer of data outside the country (the backend host).
- [ ] Consent covers one person at the device. Other people in the room (family, visitors, children)
      can be heard and have not agreed. Is the sign and the spoken line enough?
- [ ] Coercion: someone else at home can turn it on, or off. Who may change the setting?
- [ ] What a responder may do with what they hear. MTEAS records nothing, but it can not stop a
      responder recording with their own computer or phone.
- [ ] Consent wording shown on the device, in the household's language (English only today).
- [ ] How long the "started/stopped, by whom" log lines are kept (today: the system log cap).

## How it works

```
home microphone -> the listener's own stream (tee) -> 16 kHz mono PCM, 100 ms frames
  -> WSS /ws/listen/device (device token) -> relay in memory
  -> WSS /ws/listen/responder (JWT, allowed web origin) -> WebAudio playback
```

1. While it follows an accepted alert, the device adds `X-Listen-Allowed: 1` to its 3 s status request,
   only if the setting is on, a screen is connected, the microphone is open and nothing blocks it.
2. The console of the accepting responder asks `GET /api/events/{id}/listen` and shows "Listen".
3. On the click it opens its socket. The next status reply to the device carries `"listen": true`.
4. The device puts up the sign, waits until the screen confirms it (every second from then on), says
   "A responder can hear you", connects and sends.

**The device decides.** A server can only ask. The setting lives in the device's local configuration
and is changed only through the local screen link (same machine). A screen that is closed, hidden or
not updating means no audio, so a node without a screen never sends any.

## Limits

| | |
|---|---|
| Time | 5 minutes in total per alert, enforced by the device and the server |
| Frames | at most 6400 bytes; bad frames end the session |
| Rate | 32 kB/s plus one second of burst; the rest is dropped |
| Buffers | 5 frames (0.5 s) on the device and on the server; the oldest is dropped. Console: audio more than 0.6 s behind is dropped |
| Connections | `MTEAS_RL_LISTEN`, default 30 per minute per address |
| Re-check | the server re-checks the account and the incident every second |
| Silence | device or responder quiet for 6 s ends the session |

## Known limits

- "Stops immediately": actions at the home stop the microphone at once; resolve and false alarm on the
  server close the relay at once. Audio already sent and in the network or the console's buffer (under
  a second) can still play.
- The sign can not know that another window covers it or that the display is switched off.
- Listening can start only while the device follows the alert (15 minutes after delivery) and only for
  its latest alert.
- It needs the running voice listener (it shares that microphone stream). If offline speech is not
  installed, there is no live listening.
- Short gaps are possible while the device itself is busy.
- One listener at a time: an added service gets "Another unit is listening" while the first listens.
- Sessions are held in one server process (like the live alert feed).
- A device restart forgets its 5 minute count and the "Stop listening to me" choice; the server keeps
  its own count and block only until it restarts.
- The PyQt fallback app (`gui/`) has no live listening.
