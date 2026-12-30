"""Follows one alert from "sending" to "closed" and says each step once.

It only observes: sending, retry and spool behaviour stay in BackendClient.
Statuses: sending, queued, failed, sent, accepted, escalated, resolved,
cancelled, false_alarm. Only the most recent alert is followed.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable, List, Optional

from . import messages

log = logging.getLogger("mteas.followup")

POLL_S = 3.0
FOLLOW_S = 15 * 60
FINAL = ("resolved", "false_alarm", "failed")
_FALSE_ALARM_OK_FROM = ("sent", "accepted", "escalated")


class AlertFollower:
    def __init__(self, client, say: Callable[..., None], stop_event: Optional[threading.Event] = None,
                 poll_s: float = POLL_S, follow_s: float = FOLLOW_S,
                 clock: Callable[[], float] = time.monotonic):
        self.client = client
        self.say = say                  # say(text, interrupt=bool); must not block
        self.stop_event = stop_event or threading.Event()
        self.poll_s = poll_s
        self.follow_s = follow_s
        self.clock = clock
        self._lock = threading.RLock()
        self._sinks: List[Callable[[dict], None]] = []
        self._cur: Optional[dict] = None
        self._known: set = set()        # keys of alerts begun in this run
        self.on_poll: Optional[Callable[[int, dict], None]] = None   # every status reply

    # ------------------------------------------------------------ observers
    def on_change(self, sink: Callable[[dict], None]) -> None:
        self._sinks.append(sink)

    def _publish(self, msg: dict) -> None:
        for sink in list(self._sinks):
            try:
                sink(msg)
            except Exception:
                log.exception("alert observer failed")

    @staticmethod
    def _msg(a: dict) -> dict:
        msg = {"type": "alert", "status": a["status"], "event_id": a["event_id"], "unit": a["unit"]}
        if a.get("by_others"):          # not the resident's own "false alarm"
            msg["by_others"] = True
        if a.get("service"):            # the screen shows that service's sign
            msg["service"] = a["service"]
        if a.get("named"):              # the person already said what is happening
            msg["named"] = a["named"]
        if a.get("source"):             # "door": raised by the watch, not by a person
            msg["source"] = a["source"]
        if a.get("people"):             # trusted people and volunteers, never responders
            msg["people"] = a["people"]
        if a.get("backup"):             # the backup text for an alert that did not get through
            msg["backup"] = a["backup"]
        return msg

    def snapshot(self) -> Optional[dict]:
        """The alert frame for a newly connected screen, or None if nothing is active."""
        with self._lock:
            a = self._cur
            if a is None or a["status"] in FINAL:
                return None
            if a["since"] is not None and self.clock() - a["since"] >= self.follow_s:
                return None
            return self._msg(a)

    def _set(self, status: str, line: str, interrupt: bool = False, **kw) -> None:
        """Caller holds the lock."""
        self._cur.update(status=status, **kw)
        self.say(line, interrupt=interrupt)
        self._publish(self._msg(self._cur))

    # -------------------------------------------------------- alert journey
    def begin(self, key: str, service: Optional[str] = None, named: Optional[str] = None,
              source: Optional[str] = None) -> None:
        with self._lock:
            self._known.add(key)
            self._cur = {"key": key, "status": "sending", "event_id": None, "unit": None,
                         "since": None, "escalated": False, "service": service,
                         "named": named, "source": source}
            self._set("sending", messages.SENDING, interrupt=True)

    def delivered(self, key: Optional[str], event_id: Optional[int],
                  source: Optional[str] = None) -> None:
        """The backend has the alert (first try or a later spool replay)."""
        with self._lock:
            a = self._cur
            if key not in self._known and (a is None or a.get("adopted")):
                # spooled before a restart: still a real alert, so follow it
                a = self._cur = {"key": key, "status": "queued", "event_id": None, "unit": None,
                                 "since": None, "escalated": False, "adopted": True,
                                 "source": source}
            if a is None or a["key"] != key or a["status"] not in ("sending", "queued"):
                return
            self._set("sent", messages.DELIVERED, event_id=event_id, since=self.clock())
        if isinstance(event_id, int) and hasattr(self.client, "alert_status"):
            threading.Thread(target=self._poll, args=(a,), name="mteas-follow", daemon=True).start()

    def queued(self, key: str) -> None:
        self._undelivered(key, "queued", messages.QUEUED, ("sending",))

    def failed(self, key: str) -> None:
        self._undelivered(key, "failed", messages.FAILED, ("sending", "queued"))

    def _undelivered(self, key, status, line, allowed) -> None:
        with self._lock:
            a = self._cur
            if a is not None and a["key"] == key and a["status"] in allowed:
                self._set(status, line)

    def backup(self, key: str, result: dict) -> None:
        """A backup text was tried for this alert. The status is not touched."""
        status = result.get("status")
        # with no one set up there is nothing to say aloud: the screen shows it
        line = (None if status == "no_contacts"
                else messages.BACKUP_FAILED if status != "sent"
                else messages.BACKUP_DEMO if result.get("simulated") else messages.BACKUP_SENT)
        with self._lock:
            a = self._cur
            if a is None or a["key"] != key:
                return
            a["backup"] = result
            if line:
                self.say(line, interrupt=False)
            self._publish(self._msg(a))

    def cancelled(self) -> Optional[dict]:
        """A countdown was cancelled. Returns the frame of an earlier alert that
        is still active (so the screen can show it again), else None."""
        with self._lock:
            earlier = self.snapshot()
            msg = {"type": "alert", "status": "cancelled", "event_id": None, "unit": None}
            if earlier:                     # "no one was alerted" would be untrue
                msg["earlier_open"] = True
            self.say(messages.CANCELLED_EARLIER_OPEN if earlier else messages.CANCELLED, interrupt=True)
            self._publish(msg)
            return earlier

    # --------------------------------------------------------------- status
    def _live(self, a: dict) -> bool:
        return self._cur is a and a["status"] not in FINAL

    def apply_status(self, a: dict, data: dict) -> None:
        with self._lock:
            if not self._live(a) or data.get("id", a["event_id"]) != a["event_id"]:
                return
            self._apply_people(a, data.get("people"))
            status = data.get("status")
            if status == "accepted" and a["status"] != "accepted":
                unit = data.get("responder_unit")
                unit = unit if isinstance(unit, str) and unit else None
                self._set("accepted", messages.accepted(unit), unit=unit)
            elif status in ("resolved", "cancelled"):
                self._set("resolved", messages.RESOLVED)
            elif status == "false_alarm":
                if a.get("marking"):        # the resident's own request is on its way
                    self._set("false_alarm", messages.FALSE_ALARM)
                else:
                    self._set("false_alarm", messages.FALSE_ALARM_BY_OTHERS,
                              interrupt=True, by_others=True)
            elif status == "sent" and data.get("escalated") is True and not a["escalated"] and a["status"] == "sent":
                self._set("escalated", messages.ESCALATED, escalated=True)

    def _apply_people(self, a: dict, people) -> None:
        """Caller holds the lock. Says each "I'm going" once; the status is not touched."""
        if not isinstance(people, dict) or people == a.get("people"):
            return
        a["people"] = people
        heard = a.setdefault("heard_going", set())
        going = people.get("going")
        for person in going if isinstance(going, list) else []:
            if not isinstance(person, dict) or person.get("id") in heard:
                continue
            heard.add(person.get("id"))
            name, kind = person.get("name"), person.get("kind")
            if isinstance(name, str) and name:
                self.say(messages.person_going(name, kind), interrupt=False)
        self._publish(self._msg(a))

    def poll_once(self, a: dict) -> None:
        try:
            data = self.client.alert_status(a["event_id"])
            if isinstance(data, dict):
                self.apply_status(a, data)
                if self.on_poll and self._live(a):
                    self.on_poll(a["event_id"], data)
        except Exception as exc:        # silent retry: the next poll tries again
            log.debug("status poll failed: %s", type(exc).__name__)

    def _poll(self, a: dict) -> None:
        while not self.stop_event.wait(self.poll_s):
            if not self._live(a) or self.clock() - a["since"] >= self.follow_s:
                return
            self.poll_once(a)

    # ---------------------------------------------------------- false alarm
    def false_alarm(self) -> bool:
        """Ask the backend (in the background). False if there is nothing to mark."""
        with self._lock:
            a = self._cur
            if (a is None or a["status"] not in _FALSE_ALARM_OK_FROM or a["event_id"] is None
                    or not hasattr(self.client, "false_alarm")):
                return False
            a["marking"] = True

        def run():
            try:
                ok = self.client.false_alarm(a["event_id"])
            except Exception:
                ok = False
            with self._lock:
                a["marking"] = False
                if not self._live(a):
                    return
                if ok:
                    self._set("false_alarm", messages.FALSE_ALARM)
                else:
                    self.say(messages.FALSE_ALARM_FAILED, interrupt=False)
                    # unchanged status; the screen must show that it did not work
                    self._publish({**self._msg(a), "false_alarm_failed": True})

        threading.Thread(target=run, daemon=True).start()
        return True
