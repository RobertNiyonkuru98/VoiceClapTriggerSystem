"""Is the device on mains or on battery, and is the battery low?

A power source answers `read()` with "mains", "battery", "battery_low" or
"unknown". Two exist:
  * SimPower  - the demo: set from the screen (--sim-power or --simulate).
  * GpioPower - a UPS board on a Pi that has "mains present" and "battery low"
    signal pins. NOT TRIED ON HARDWARE (docs/POWER_AND_BACKUP.md). A bare Pi has
    no battery and can not sense a power cut.
"""
from __future__ import annotations

import logging
import threading
from typing import Callable, List, Optional

log = logging.getLogger("mteas.power")

STATES = ("mains", "battery", "battery_low", "unknown")
POLL_S = 2.0
HOLD = 2          # a new reading must be seen this many polls in a row (a flickering supply)


class SimPower:
    simulated = True

    def __init__(self, state: str = "mains"):
        self.state = state

    def read(self) -> str:
        return self.state

    def set(self, state) -> bool:
        if state not in ("mains", "battery", "battery_low"):
            return False
        self.state = state
        return True


class GpioPower:
    """`mains` and `low` are gpiozero-like inputs with `.value`."""
    simulated = False

    def __init__(self, mains, low=None, mains_active: int = 1, low_active: int = 0):
        self.mains, self.low = mains, low
        self.mains_active, self.low_active = mains_active, low_active

    def read(self) -> str:
        if int(self.mains.value) == self.mains_active:
            return "mains"
        if self.low is not None and int(self.low.value) == self.low_active:
            return "battery_low"
        return "battery"


class BrokenPower:
    """A sensor that could not be opened: never claim the mains is there."""
    simulated = False

    def read(self) -> str:
        return "unknown"


class PowerMonitor:
    def __init__(self, source=None):
        self.source = source
        self.state: Optional[str] = None if source is None else "unknown"
        self._seen: tuple = ("", 0)
        self._sinks: List[Callable[[str, str], None]] = []     # (new, previous)
        self._lock = threading.Lock()

    @property
    def fitted(self) -> bool:
        return self.source is not None

    def on_change(self, sink: Callable[[str, str], None]) -> None:
        self._sinks.append(sink)

    def frame(self) -> dict:
        return {"type": "power", "state": self.state,
                "simulated": bool(getattr(self.source, "simulated", False))}

    def tick(self, hold: int = HOLD) -> None:
        if self.source is None:
            return
        try:
            reading = self.source.read()
        except Exception as exc:
            log.warning("power sensor failed (%s)", type(exc).__name__)
            reading = "unknown"
        with self._lock:
            count = self._seen[1] + 1 if self._seen[0] == reading else 1
            self._seen = (reading, count)
            if reading == self.state or count < hold:
                return
            previous, self.state = self.state, reading
        log.info("power: %s", reading)
        for sink in list(self._sinks):
            try:
                sink(reading, previous)
            except Exception:
                log.exception("power observer failed")
