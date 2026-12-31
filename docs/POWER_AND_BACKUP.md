# Lost connection, power cuts and the backup text

Home device only. **Nothing here has been tried on hardware**: there is no Pi, UPS board or GSM modem
in this project yet. Power and the modem are simulated.

## What the home is told

| Event | Screen (every page) | Said once |
|---|---|---|
| Internet or server lost | "No connection" | yes |
| It returns | "Connection is back" (20 s) | yes |
| Mains off | "Power is off. Running on battery." | yes |
| Battery low | "Battery low" | yes |
| Mains back | "Power is back" (20 s) | yes |

"No internet" and "server down" are one state: they mean the same to the person at home. The heartbeat
runs every 15 s and two misses (5 s apart) count as lost, so expect about 20 s, longer when requests
time out instead of failing at once. Nothing is said over a countdown, a clap window or practice, and
quiet mode silences these lines too.

## Backup text

When an activated alert can not get through (all retries failed and it was saved on the device), the
device texts each of the household's **trusted people** (the People page, at most 5). The numbers are
copied to `mteas_contacts.json` on the device while the server is reachable (readable by the device
user only), so a home that added nobody, or has never been online with them, has no backup.

* One round of texts per alert. The saved alert is sent to the server when the connection returns,
  with the same `client_event_id`, so responders get one incident.
* The server then sends its usual message with a link to the trusted people. They can therefore get
  two different messages about one alert: the device's text and, later, the server's link.
* The screen never says anyone received a text.
* With all retries the text goes out up to about half a minute after the press (10 s timeout, 3 tries).
* Only an alert raised while the device is running is texted; one replayed after a restart is not.

**Only `SimulatedGsmModem` exists.** It logs the message (number masked) and sends nothing. The screen
says "Demo: no real text sent" and the device says so too.

A real modem is a class with `simulated = False` and `send(to, text)` that raises on failure
(`mteas/backup.py`), for example a USB or serial GSM module driven with AT commands. It also needs a
SIM with credit, mobile coverage at the home and power from the same battery.

## Demo

    python -m pi.node --ui-port 8770 --sim-power --sim-network --backend-url ... --device-token ...

(`--simulate` includes both.) Open the device screen with `?dev=1`, then Developer: "Cut the internet",
"Power cut", "Battery low". Add a trusted person with a made-up number first.

## Power on a real Pi

A bare Raspberry Pi has no battery and can not sense a power cut: it just stops. It needs a UPS board
(HAT or USB) that keeps it running and has a signal pin for "mains present" or "mains lost", and ideally
one for "battery low". Read the board's manual for the pins and levels:

    python -m pi.node ... --mains-pin <BCM> --mains-active 1 --battery-low-pin <BCM> --battery-low-active 0

Use `--mains-active 0` if the board raises its pin when the mains is *lost*. Boards that report only
over I2C need another `read()` class in `mteas/power.py`. If the pins can not be opened the state is
"unknown" and nothing is claimed. The router and the screen need backup power too.

## What responders and the administrator see

The heartbeat carries `mains`, `battery` or `battery_low` (migration 0006). The admin Households page
shows it next to "Device silent"; a responder's open incident shows "Home device on battery",
"battery low" or "silent for N min", refreshed every 30 s.
