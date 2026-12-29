"""Watch my home: the door is watched while the household sleeps or is away.

    off -> arming (Away only: time to go out) -> armed -> entry (time to turn it off)
        -> alerted (one alert was raised; nothing more until it is closed or the watch is turned off)

Only a door that was seen closed and then seen open starts the warning, so
starting or restarting the device never raises an alert by itself. The armed
state and the PIN (salted hash) are kept in a small file. Comings and goings are
not sent anywhere. See docs/WATCH_MODE.md, also for what this can not do.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import secrets
import threading
import time
from typing import Callable, List, Optional

from . import messages

log = logging.getLogger("mteas.watch")

MODES = ("sleeping", "away")
TICK_S = 0.2
STABLE_SAMPLES = 2          # a new door reading must be seen twice (contact bounce)
WARN_EVERY_S = 6.0          # the door warning is repeated this often
PIN_TRIES = 5
PIN_LOCK_S = 30.0
_PIN_ROUNDS = 100_000


class SimDoor:
    """A door that is opened from the screen, for the demo and the tests."""
    simulated = True

    def __init__(self, value: str = "closed"):
        self.value = value

    def set(self, value: str) -> None:
        if value in ("closed", "open", "fault"):
            self.value = value

    def read(self) -> str:
        return self.value


class GpioDoor:
    """A reed switch that conducts to ground while the door is closed (internal pull-up).

    With `check`, the second contact of a three-wire switch (conducts while the
    door is open): if neither or both conduct, a wire is off or shorted. With one
    wire pair only, a cut wire can not be told from an open door."""
    simulated = False

    def __init__(self, contact, check=None):
        self.contact, self.check = contact, check       # .value is 1 while the pin is at ground

    def read(self) -> str:
        try:
            closed = bool(self.contact.value)
            if self.check is None:
                return "closed" if closed else "open"
            opened = bool(self.check.value)
        except Exception:
            return "fault"
        if closed == opened:
            return "fault"
        return "closed" if closed else "open"


class BrokenDoor:
    """A sensor that was asked for and could not be set up."""
    simulated = False

    def read(self) -> str:
        return "fault"


def _valid_pin(pin) -> bool:
    return isinstance(pin, str) and len(pin) == 4 and pin.isascii() and pin.isdigit()


def _hash(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), _PIN_ROUNDS).hex()


class Watch:
    def __init__(self, sensor, path: Optional[str], say: Callable[..., None],
                 on_trigger: Callable[[str, bool], None],
                 entry_s: Callable[[], float] = lambda: 30, exit_s: Callable[[], float] = lambda: 45,
                 clock: Callable[[], float] = time.monotonic):
        self.sensor = sensor            # None = no door sensor fitted
        self.path = path
        self.say = say                  # say(line, silent); must not block
        self.on_trigger = on_trigger    # on_trigger(mode, silent): raise the door alert
        self.entry_s, self.exit_s = entry_s, exit_s
        self.clock = clock
        self._lock = threading.RLock()
        self._sinks: List[Callable[[dict], None]] = []
        self.state = "off"
        self.mode: Optional[str] = None
        self.silent = False
        self.door = "none" if sensor is None else "closed"
        self._seen: Optional[str] = None        # last settled reading of this run
        self._last_good: Optional[str] = None   # last "closed" or "open" of this run
        self._candidate, self._count = None, 0
        self._pin: Optional[dict] = None
        self._deadline = 0.0
        self._total = 0
        self._next_warning = 0.0
        self._wrong = 0
        self._locked_until = 0.0
        self._published = None
        self.notice: Optional[str] = None       # "restarted" | "interrupted" | "lost" | "not_saved"
        self._boot_line: Optional[str] = None
        self._load()

    # ---------------------------------------------------------------- storage
    def _load(self) -> None:
        if not self.path or not os.path.exists(self.path):
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            state, mode, pin = data["state"], data.get("mode"), data.get("pin")
            if state not in ("off", "arming", "armed", "entry", "alerted"):
                raise ValueError("unknown state")
            if state != "off" and mode not in MODES:
                raise ValueError("unknown mode")
            if pin is not None:
                bytes.fromhex(pin["salt"]), bytes.fromhex(pin["hash"])
        except Exception as exc:
            log.error("watch settings unreadable (%s): the door is NOT watched", type(exc).__name__)
            self.notice, self._boot_line = "lost", messages.WATCH_LOST
            return
        self._pin = pin
        if state == "off":
            return
        self.mode, self.silent = mode, data.get("silent") is True
        # Never carry a countdown over a restart: it would raise an alert because of the restart.
        self.state = "alerted" if state == "alerted" else "armed"
        if state == "entry":
            self.notice, self._boot_line = "interrupted", messages.WATCH_INTERRUPTED
        else:
            self.notice, self._boot_line = "restarted", messages.WATCH_RESTARTED

    def _save(self) -> None:
        if not self.path:
            return
        data = {"state": self.state, "mode": self.mode, "silent": self.silent, "pin": self._pin}
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except OSError as exc:
            log.error("watch settings not saved (%s): they will be lost at a restart", exc.strerror)
            self.notice = "not_saved"

    # -------------------------------------------------------------- observers
    def on_change(self, sink: Callable[[dict], None]) -> None:
        self._sinks.append(sink)

    @property
    def on(self) -> bool:
        return self.state != "off"

    @property
    def fitted(self) -> bool:
        """Whether a screen has anything to show: a device without a door sensor has no watch."""
        return self.sensor is not None or self.on or self.notice is not None

    @property
    def pin_set(self) -> bool:
        return self._pin is not None

    def frame(self) -> dict:
        with self._lock:
            left = None
            if self.state in ("arming", "entry"):
                left = max(0, math.ceil(self._deadline - self.clock()))
            return {"type": "watch", "state": self.state, "mode": self.mode, "silent": self.silent,
                    "seconds_left": left, "total": self._total if left is not None else None,
                    "door": self.door, "simulated": bool(getattr(self.sensor, "simulated", False)),
                    "pin": self.pin_set, "notice": self.notice,
                    "entry_seconds": int(self.entry_s()), "exit_seconds": int(self.exit_s())}

    def publish(self) -> None:
        """Tell the screens, if anything they show has changed."""
        if not self.fitted:
            return
        msg = self.frame()
        with self._lock:
            if msg == self._published:
                return
            self._published = msg
        for sink in list(self._sinks):
            try:
                sink(msg)
            except Exception:
                log.exception("watch observer failed")

    def _run(self, todo: list) -> None:
        """Speech and the alert happen outside the lock: they take other locks."""
        for fn, *args in todo:
            try:
                fn(*args)
            except Exception:
                log.exception("watch action failed")
        self.publish()

    # --------------------------------------------------------------- controls
    def arm(self, mode: str, silent: bool = False) -> Optional[str]:
        """None, or why the watch was not turned on."""
        todo: list = []
        with self._lock:
            error = None
            if mode not in MODES:
                return "Choose Sleeping or Away."
            if self.state != "off":
                return "The watch is already on. Turn it off first."
            self._read(todo)
            if self.door == "none":
                return "There is no door sensor. The door can not be watched."
            if self.door == "fault":
                error = messages.WATCH_FAULT
            elif self.door == "open":
                error = messages.WATCH_CLOSE_DOOR
            if error:
                todo.append((self.say, error, False))
            else:
                self.mode, self.notice = mode, None
                self.silent = silent and mode == "sleeping"
                if mode == "away":
                    self._total = int(self.exit_s())
                    self._deadline = self.clock() + self._total
                    self.state = "arming"
                    todo.append((self.say, messages.WATCH_LEAVING, False))
                else:
                    self.state = "armed"
                    todo.append((self.say, messages.WATCH_SLEEPING, False))
                self._save()
        self._run(todo)
        return error

    def _check_pin(self, pin) -> Optional[str]:
        if self._pin is None:
            return None
        if self.clock() < self._locked_until:
            return "Too many wrong PINs. Wait a moment."
        if _valid_pin(pin) and secrets.compare_digest(_hash(pin, self._pin["salt"]), self._pin["hash"]):
            self._wrong = 0
            return None
        self._wrong += 1
        if self._wrong >= PIN_TRIES:
            self._wrong = 0
            self._locked_until = self.clock() + PIN_LOCK_S
        return "Wrong PIN."

    def disarm(self, pin: Optional[str] = None) -> Optional[str]:
        """None, or why the watch is still on."""
        with self._lock:
            if self.state == "off":
                return None
            error = self._check_pin(pin)
            if error:
                return error
            self.state, self.mode, self.silent, self.notice = "off", None, False, None
            self._save()
        self._run([(self.say, messages.WATCH_OFF, False)])
        return None

    def set_pin(self, pin: str, old: Optional[str] = None) -> Optional[str]:
        """Choose, change or (with "") remove the household PIN. Only while the watch is off."""
        with self._lock:
            if self.state != "off":
                return "Turn off the watch first."
            error = self._check_pin(old)
            if error:
                return error
            if pin == "":
                self._pin = None
            elif _valid_pin(pin):
                salt = secrets.token_hex(16)
                self._pin = {"salt": salt, "hash": _hash(pin, salt)}
            else:
                return "A PIN is 4 numbers."
            self._save()
        self.publish()
        return None

    def alert_closed(self) -> None:
        """The door alert was closed by a responder or marked a false alarm: watch again."""
        with self._lock:
            if self.state != "alerted":
                return
            self.state = "armed"
            self._save()
        self.publish()

    # ------------------------------------------------------------------ time
    def _read(self, todo: list) -> None:
        """Caller holds the lock."""
        if self.sensor is None:
            return
        value = self.sensor.read()
        if self._seen is not None and value != self._seen:
            if value != self._candidate:
                self._candidate, self._count = value, 0
            self._count += 1
            if self._count < STABLE_SAMPLES:
                return
        self._candidate, self._count = None, 0
        if value == self._seen:
            return
        self._seen = self.door = value
        if value == "fault":
            if self.on:
                todo.append((self.say, messages.WATCH_FAULT, self.silent))
            return
        opened = value == "open" and self._last_good == "closed"
        self._last_good = value
        if opened and self.state == "armed":
            self._total = int(self.entry_s())
            self._deadline = self.clock() + self._total
            self._next_warning = 0.0
            self.state, self.notice = "entry", None
            self._save()
            log.warning("door opened while watched: %d s to turn it off", self._total)

    def tick(self) -> None:
        todo: list = []
        with self._lock:
            first = self._seen is None
            self._read(todo)
            now = self.clock()
            if self._boot_line:
                todo.append((self.say, self._boot_line, self.silent))
                self._boot_line = None
            if first and self.state == "armed" and self.door == "open":
                todo.append((self.say, messages.WATCH_NOT_CLOSED, self.silent))
            if self.state == "arming" and now >= self._deadline:
                self.state = "armed"
                self._save()
                line = {"closed": messages.WATCH_AWAY, "fault": messages.WATCH_FAULT}.get(
                    self.door, messages.WATCH_NOT_CLOSED)
                todo.append((self.say, line, False))
            elif self.state == "entry":
                if now >= self._deadline:
                    self.state = "alerted"
                    self._save()                # first: a restart here must not raise it twice
                    todo.append((self.on_trigger, self.mode, self.silent))
                elif now >= self._next_warning:
                    self._next_warning = now + WARN_EVERY_S
                    todo.append((self.say, messages.door_warning(math.ceil(self._deadline - now)),
                                 self.silent))
        self._run(todo)
