# Watch my home (FR 17)

One door is watched while the household sleeps or is away. No cameras. It is a warning device, not a
burglar alarm system, and nothing on this page has been tried with real hardware or real users.

## How it works
| State | What happens |
|---|---|
| Off | Choose **Sleeping** or **Away** on the Watch tab. Refused while the door reads open or the sensor is broken. |
| Arming (Away) | 45 s to go out and close the door (10 to 180). |
| Watching | A door that was seen closed and is then seen open starts the warning. |
| Door warning | 30 s (10 to 120): the screen turns red with a countdown, and the device says so about every 6 s. Turn the watch off. |
| Alert raised | Police and the trusted people are told "door opened while watched". No further door alert until the watch is turned off, or a responder closes this one within 15 minutes (then it watches again). |

- **Silent sleeping** ("No sound at the door"): the warning and the alert are on the screen only.
- "Quiet alerts" in Settings does not silence the door warning; the silent choice does.
- HELP works as always. Practice mode and the watch can not be on together.
- Turning the watch off during the warning sends nothing, and no record of it leaves the device.

## Turning it off: PIN or no PIN
**Default: no PIN.** The warning is turned off with one press, the STOP button or Esc; while
watching, the button must be held. This is the safe default for a household that may not read or may
forget numbers: a forgotten PIN sends police to the household's own door, and repeated false calls
teach everyone to ignore the alarm. The price: **anyone who reaches the screen in time can turn it
off**, including an intruder who knows the device.

**With a 4-number PIN:** turning it off needs the PIN, STOP and Esc do nothing for the door alert,
trusted people and server settings can not be changed while watching, and the alert can only be marked
a false alarm on the device after the watch is turned off. Five wrong PINs pause the keypad for 30 s.
A forgotten PIN can only be removed by someone with access to the device's computer: stop MTEAS and
delete the watch state file (this also turns the watch off).

## Restarts
The watch and the PIN (as a salted hash) are kept in `mteas_watch.json` (`--watch-state`).
- After a restart the watch is still on. **A restart never raises an alert**: the door must be seen
  closed and then open again.
- A restart during the door warning drops the warning. The screen and voice say so; nothing is sent.
- If the file can not be read, the watch is off, and the device says so.

## Wiring a reed switch
A reed switch on the frame, its magnet on the door. Use one that **conducts while the magnet is next
to it** (a common "MC-38" door contact). No resistor is needed (the Pi's pull-up is used). Never
connect a GPIO pin to 5 V.

**Two wires** (`--door-pin 27`):

    GPIO 27 (physical pin 13) ---- switch ---- GND (physical pin 14)

A cut or unplugged wire reads the same as an open door. While watching, it therefore starts the door
warning; when off, the screen shows "Door open, or sensor unplugged" and the watch can not be turned on.

**Three wires, shows a broken cable** (`--door-pin 27 --door-check-pin 23`), needs a changeover
(SPDT) reed switch with COM, NO and NC:

    COM ---- GND
    NO  (conducts with the magnet near)   ---- GPIO 27
    NC  (conducts with the magnet away)   ---- GPIO 23 (physical pin 16)

Neither or both conducting is shown and said as "sensor not working" (no alert is sent for that alone).

Run: `python -m pi.node --door-pin 27 --ui-port 8770 ...`. Pins 17 (cancel) and 22 (silent) are used
elsewhere. Without `--door-pin` the device has no watch.

## Demo without hardware
`--sim-door` (also implied by `--simulate`) adds "Open the door" and "Break the sensor" buttons to the
Watch tab, marked **Demo sensor**. `scripts/start-local.ps1` turns it on. The alert it raises is real.

## What responders and others see
- The event has `keyword` `door:sleeping` or `door:away` and category `police`. No schema change.
- Responder screens: "Door sensor", "Door opened while watched. A door sensor, not a person: less
  certain than a HELP press", and whether the household was asleep or away.
- Trusted people: "the door of ... was opened while it was watched. It may not be a break-in."
  (SMS is still simulated, `docs/PEOPLE_AROUND_HOME.md`.) Community first responders are not told.
- The two questions are not asked. False-alarm marking and the 30-day count apply as for any alert.
- If a person's own alert is still open, the door alert is sent too, and the home screen stays on the
  person's alert.

## Honest limits
- **Only the fitted door is watched.** Not windows, walls, roofs or a second door.
- A door removed, a hole beside it, or a strong magnet held at the switch is not noticed.
- Without power or with the device destroyed there is no alert, and nobody is told that it stopped
  (there is no battery, and no server-side "device went quiet" warning).
- A door opened while the device was off is not reported afterwards.
- Without a network the alert is saved and sent later; it may arrive long after the break-in.
- A speaker that is off, unplugged or too quiet means a household member may not hear the warning.
- Entry delay gives an intruder the same seconds it gives the family.
- Family members, wind and loose doors will cause false alerts. Police capacity for these, and whether
  they accept sensor alerts at all, has not been agreed with anyone.
- The PIN stops casual turning off, not someone who unplugs the device (the alert then does not go)
  or who has access to its files or to the local screen connection.
- Screens and voice are English only. Not tested with people who do not read.
