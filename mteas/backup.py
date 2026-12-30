"""Backup text message for an alert that could not reach the server.

The numbers are the household's trusted people, copied from the server while it
is reachable and kept in a small file on the device. The message goes through a
`SmsModem`. Only a SIMULATED GSM modem exists: it writes the message down and
sends nothing. A text is never proof that anyone got it, and nothing here says so.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
from collections import deque
from datetime import datetime
from typing import Callable, Optional, Protocol

log = logging.getLogger("mteas.backup")

OUTBOX_LIMIT = 50
_WHAT = {"police": "police", "danger": "police", "fire": "fire", "health": "medical"}


def mask_phone(phone: str) -> str:
    return f"***{phone[-3:]}" if len(phone) > 3 else "***"


class SmsModem(Protocol):
    simulated: bool

    def send(self, to: str, text: str) -> None:
        """Hand one text to the network. Raise if that did not happen."""


class SimulatedGsmModem:
    simulated = True

    def __init__(self):
        self.outbox: deque = deque(maxlen=OUTBOX_LIMIT)

    def send(self, to: str, text: str) -> None:
        self.outbox.append({"to": to, "text": text})
        log.info("SIMULATED GSM MODEM, nothing was sent. To %s: %s", mask_phone(to), text)


def message(household: Optional[str], category: Optional[str], door: bool, when: datetime) -> str:
    who = household or "a home you know"
    what = ("Door opened while watched (a sensor, not a person)." if door
            else f"Emergency alert ({_WHAT.get(category or '', 'help')}).")
    return (f"MTEAS {when:%H:%M}: {what} Home: {who}. The home device could not reach the help "
            "centre. Please call or go to them.")


class BackupSms:
    def __init__(self, modem: SmsModem, path: Optional[str] = None,
                 token: Callable[[], str] = lambda: "", clock: Callable[[], datetime] = datetime.now):
        self.modem = modem
        self.path = path
        self.token = token
        self.clock = clock
        self._lock = threading.RLock()
        self._done: dict = {}           # alert key -> result: one alert, one round of texts
        self._cache = self._load()

    # ------------------------------------------------------------ contacts
    def _owner(self) -> str:
        """Ties the cache to this home: a device moved to another one starts empty."""
        return hashlib.sha256((self.token() or "").encode()).hexdigest()

    def _load(self) -> dict:
        if not self.path or not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError) as exc:
            log.error("backup contacts file unreadable (%s)", type(exc).__name__)
            return {}

    def _current(self) -> dict:
        return self._cache if self._cache.get("owner") == self._owner() else {}

    def contacts(self) -> list:
        return list(self._current().get("people", []))

    def remember(self, household: Optional[str] = None, people: Optional[list] = None) -> None:
        """What the server last said. None keeps what is already there."""
        with self._lock:
            new = dict(self._current())
            new["owner"] = self._owner()
            if household:
                new["household"] = household
            if people is not None:
                new["people"] = [{"name": p["name"], "phone": p["phone"]} for p in people
                                 if isinstance(p, dict) and p.get("name") and p.get("phone")]
            if new == self._cache:
                return
            self._cache = new
            if not self.path:
                return
            try:                          # phone numbers: readable by the device only
                tmp = self.path + ".tmp"
                with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w",
                          encoding="utf-8") as f:
                    json.dump(new, f)
                os.replace(tmp, self.path)
            except OSError as exc:
                log.error("cannot save the backup contacts (%s)", type(exc).__name__)

    # --------------------------------------------------------------- send
    def alert(self, key: str, category: Optional[str], door: bool = False) -> Optional[dict]:
        """Text every contact once for this alert. None if this alert already had its turn.

        status: "sent" (the modem took at least one), "failed", or "no_contacts"."""
        with self._lock:
            if key in self._done:
                return None
            self._done[key] = None
            people = self.contacts()
            text = message(self._current().get("household"), category, door, self.clock())
        sent, failed = [], 0
        for p in people:
            try:
                self.modem.send(p["phone"], text)
                sent.append({"name": p["name"], "phone": mask_phone(p["phone"])})
            except Exception as exc:
                failed += 1
                log.error("backup text to %s failed (%s)", mask_phone(p["phone"]), type(exc).__name__)
        result = {"status": "sent" if sent else "failed" if failed else "no_contacts",
                  "simulated": bool(self.modem.simulated), "to": sent, "failed": failed,
                  "text": text if sent else None}
        self._done[key] = result
        return result
