# MTEAS on TinkerCAD: wiring and bring-up

An Arduino Uno that behaves like the MTEAS home device's buttons. No board and no money needed.
Sketches: `hardware/tinkercad/bringup/bringup.ino` (checks wiring) and
`hardware/tinkercad/mteas_buttons/mteas_buttons.ino` (the device).

Not in this simulation: microphone, keyword, claps, voice, screen, the two questions, quiet mode,
and any network. You type letters to play the server.

## 1. Five ideas you need

- **Circuit:** current only flows round a closed loop, from a pin that gives 5 V, through the part, back to **GND** (0 V).
- **Resistor:** limits current. An LED with no resistor takes too much and burns. Unit: ohm (Ω).
- **LED:** works one way only. **Anode** (+, the bent leg in TinkerCAD) goes towards the pin. **Cathode** (-) goes towards GND.
- **Breadboard:** in one numbered column, holes a-e are joined; holes f-j are joined; the middle gap separates them.
  The long `-` line (rail) is joined all the way along.
- **Pull-up:** `INPUT_PULLUP` uses a resistor inside the Arduino to hold the pin at 5 V. The button connects it to GND.
  So **pressed reads LOW**, and buttons need no resistor of their own.

Why 220 Ω: an LED keeps about 2 V, so the resistor gets 5 - 2 = 3 V. Current = 3 / 220 = 14 mA.
An Uno pin is comfortable below 20 mA.

## 2. Parts (from TinkerCAD's list)

1 Arduino Uno R3, 2 Breadboard Small, 5 Pushbutton, 3 LED (red, yellow, green), 3 Resistor (set each to 220 Ω),
1 Piezo. Call the breadboards **A** (buttons) and **B** (lights and sound).

## 3. Pin table

| Arduino pin | Goes to | Extra part | Direction |
|---|---|---|---|
| D2 | HELP button | none | input, pull-up |
| D3 | POLICE button | none | input, pull-up |
| D4 | HEALTH button | none | input, pull-up |
| D5 | FIRE button | none | input, pull-up |
| D6 | STOP button | none | input, pull-up |
| D8 | red LED | 220 Ω in series | output |
| D9 | yellow LED | 220 Ω in series | output |
| D10 | green LED | 220 Ω in series | output |
| D11 | piezo `+` | none | output |
| GND | `-` rail of board A, then of board B | | 0 V |

The 5 V pin is not used.

## 4. How to run code in TinkerCAD

Circuits → your design → **Code** → change "Blocks" to **Text** → delete everything → paste the sketch →
**Start Simulation** → **Serial Monitor** (bottom of the code panel).
**Stop the simulation before you change any wire.**

Hover over a leg or hole to see its name. Tip: use black wires for GND.

## 5. Wiring, one step at a time

Do not go on until the **Check** passes.

### Step 0: the simulator works
No wires yet. Paste `bringup.ino` and start.
**Check:** the Serial Monitor prints `bring-up ready`. Stop the simulation.

### Step 1: ground
1. Arduino **GND** → any hole in the bottom `-` rail of board A.
2. Bottom `-` rail of board A → top `-` rail of board B.

**Check:** hover over each wire end: one says GND, the other ends sit on the `-` lines, not the `+` lines.

### Step 2: red LED
1. Red LED on board B: cathode (straight leg) in **e4**, anode (bent leg) in **e5**.
2. 220 Ω resistor: **d5** to **d9**.
3. Wire Arduino **D8** → **a9**.
4. Wire **a4** → top `-` rail of board B.

The loop: D8 → resistor → anode → LED → cathode → GND.
**Check:** run `bringup.ino`. The red LED turns on and off.
If dark: LED backwards, or a leg one column off.

### Step 3: yellow LED
1. LED: cathode **e12**, anode **e13**. Click it and set the colour to yellow.
2. 220 Ω: **d13** to **d17**.
3. Arduino **D9** → **a17**.
4. **a12** → top `-` rail of board B.

**Check:** red, then yellow.

### Step 4: green LED
1. LED: cathode **e20**, anode **e21**, colour green.
2. 220 Ω: **d21** to **d25**.
3. Arduino **D10** → **a25**.
4. **a20** → top `-` rail of board B.

**Check:** red, yellow, green.

### Step 5: piezo buzzer
1. Put the piezo on the **bottom half** of board B (rows f-j), legs in two different columns.
2. Wire Arduino **D11** → a free hole in the same column and half as the `+` leg.
3. Wire a free hole in the `-` leg's column → top `-` rail of board B.

**Check:** after green you hear one beep (turn your sound on).

### Step 6: HELP button
A TinkerCAD button has four legs. Two **diagonal** legs are always on opposite sides of the switch, so we use a diagonal.
1. Put the button on board A across the middle gap, near columns 2-4. Legs are in rows e and f.
   Note the left column (**L**) and the right column (**R**).
2. Arduino **D2** → row **a**, column L.
3. Row **j**, column R → bottom `-` rail of board A.

**Check:** run `bringup.ino`, click and hold the button: `pressed: HELP` appears, and stops when you let go.
If it prints all the time, you used two legs that are always joined: move one wire to the other column.

### Step 7: the other four buttons
Repeat step 6. Leave at least two empty columns between buttons. Check each one before the next.

| Button | Columns (about) | Pin | GND wire |
|---|---|---|---|
| POLICE | 7-9 | D3 → row a, L | row j, R → `-` rail |
| HEALTH | 12-14 | D4 → row a, L | row j, R → `-` rail |
| FIRE | 17-19 | D5 → row a, L | row j, R → `-` rail |
| STOP | 22-24 | D6 → row a, L | row j, R → `-` rail |

**Check:** each button prints its own name and no other.

### Step 8: the device
Stop. Replace the code with `mteas_buttons.ino`. Start and open the Serial Monitor.
**Check:** `[ready]` appears and the green LED winks every 3 seconds.

## 6. What the lights and sounds mean

| State | Lights | Sound |
|---|---|---|
| Ready | green wink every 3 s | none |
| Countdown (10 s) | red blinks each second | beep each second, higher for the last 5 |
| Sending | yellow blinks fast | none |
| Waiting | yellow blinks slowly | none |
| No answer (escalated) | yellow and red take turns | beep every 5 s |
| Help coming | green on | two rising notes |
| Not connected (saved) | two red flashes every 2 s | low beep every 5 s |
| Could not send | red on | one long low beep |
| Closed / false alarm | green blinks slowly | none |

The patterns are choices for this simulation; the real device speaks and shows a screen.

## 7. Serial Monitor commands (you are the server)

Type one letter, press **Send**.

| Letter | Means | Works when |
|---|---|---|
| `r` | server received the alert | sending, not connected |
| `q` | no connection, alert saved | sending |
| `x` | server refused it | sending, not connected |
| `a` | a responder accepted | waiting, no answer |
| `e` | nobody answered (skip the 60 s wait) | waiting |
| `d` | responder closed the alert | waiting, no answer, help coming |
| `f` | responder marked it a false alarm | waiting, no answer, help coming |

Buttons: HELP and POLICE go to the police, HEALTH and FIRE to their service. STOP cancels a countdown.
After the alert is received, STOP **twice** within 3 s marks a false alarm (on the real device this is a
screen button with a confirm step). STOP also clears a closed or failed alert.

## 8. Full test (do all six)

1. FIRE, then STOP before 10 s → "No one was alerted", back to ready.
2. HELP, wait 10 s, `r`, `a` → yellow fast, yellow slow, green.
3. HEALTH, wait, `q` (red double flash), then `r` → waiting. This is the offline alert being delivered later.
4. POLICE, wait, `r`, then wait 60 s → no answer. Then `a`.
5. FIRE, wait, `r`, STOP, STOP → false alarm.
6. While waiting, press another service, then STOP → the earlier alert is shown again.

## 9. If something is wrong

| You see | Likely cause |
|---|---|
| Nothing at all | simulation not started, or code is still in Blocks mode |
| One LED never lights | LED reversed, wrong column, or its `-` wire missing |
| LED shows a warning star | resistor missing or set far below 220 Ω |
| A button does nothing | its `-` wire is missing, or board A's rail is not joined to GND |
| A button is "always pressed" | both wires are on legs that are joined inside: use a diagonal |
| Strange letters in Serial Monitor | it must be 9600 baud |

## 10. Later, on a real board

The same sketch and wiring should work on a real Uno, but this has **not** been tried on hardware.
A real piezo must be a passive one (an active buzzer cannot change pitch).
