"""Practice mode: a household rehearses the whole flow and nothing leaves the device.

The engine does the guarding (`EmergencySystem.practice`): a practice countdown
never reaches `dispatch_fn`. This class only holds how long practice lasts and
plays what follows a countdown, so a person has seen "help is coming" before the
day they need it. It never touches the alert follower or the backend.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable, List, Optional

from . import messages

log = logging.getLogger("mteas.practice")

PRACTICE_S = 5 * 60         # practice ends by itself
SENDING_S = 2.0             # how long each rehearsed step stays
WAITING_S = 4.0


class Practice:
    def __init__(self, say: Callable[..., None], on_expire: Callable[[], None],
                 duration_s: float = PRACTICE_S, sending_s: float = SENDING_S,
                 waiting_s: float = WAITING_S, clock: Callable[[], float] = time.monotonic):
        self.say = say                      # say(text, interrupt=bool); must not block
        self.on_expire = on_expire
        self.duration_s, self.sending_s, self.waiting_s = duration_s, sending_s, waiting_s
        self.clock = clock
        self._lock = threading.RLock()
        self._sinks: List[Callable[[dict], None]] = []
        self.active = False
        self.stage = "ready"                # ready | sending | waiting | coming | cancelled
        self.service: Optional[str] = None
        self._ends = 0.0
        self._expiry: Optional[threading.Timer] = None
        self._next: Optional[threading.Timer] = None
        self._step = 0                      # bumps to drop a rehearsed step still waiting

    def on_change(self, sink: Callable[[dict], None]) -> None:
        self._sinks.append(sink)

    def frame(self) -> dict:
        with self._lock:
            if not self.active:
                return {"type": "practice", "on": False}
            return {"type": "practice", "on": True, "stage": self.stage, "service": self.service,
                    "seconds_left": max(0, round(self._ends - self.clock()))}

    def _publish(self) -> None:
        msg = self.frame()
        for sink in list(self._sinks):
            try:
                sink(msg)
            except Exception:
                log.exception("practice observer failed")

    def start(self) -> None:
        with self._lock:
            self._drop()
            self.active, self.stage, self.service = True, "ready", None
            self._ends = self.clock() + self.duration_s
            self._expiry = self._timer(self.duration_s, self.on_expire)
        self.say(messages.PRACTICE_ON, interrupt=True)
        self._publish()

    def end(self) -> bool:
        with self._lock:
            if not self.active:
                return False
            self.active = False
            self._drop()
        self._publish()
        return True

    # ------------------------------------------------------- rehearsed steps
    def counting(self, service: Optional[str]) -> None:
        with self._lock:
            self._drop_step()
            self.stage, self.service = "ready", service
        self._publish()

    def cancelled(self) -> None:
        self._show("cancelled", messages.PRACTICE_CANCELLED)

    def sent(self) -> None:
        """The countdown ran out: play what a real alert would look like."""
        self._show("sending", messages.PRACTICE_SENT)
        with self._lock:
            step = self._step
            self._next = self._timer(self.sending_s, lambda: self._then(step, "waiting"))

    def _then(self, step: int, stage: str) -> None:
        with self._lock:
            if step != self._step or not self.active:
                return
            self.stage = stage
            if stage == "waiting":
                self._next = self._timer(self.waiting_s, lambda: self._then(step, "coming"))
        if stage == "coming":
            self.say(messages.PRACTICE_COMING, interrupt=False)
        self._publish()

    def _show(self, stage: str, line: str) -> None:
        with self._lock:
            if not self.active:
                return
            self._drop_step()
            self.stage = stage
        self.say(line, interrupt=True)
        self._publish()

    # ---------------------------------------------------------------- timers
    @staticmethod
    def _timer(seconds: float, fn) -> threading.Timer:
        t = threading.Timer(seconds, fn)
        t.daemon = True
        t.start()
        return t

    def _drop_step(self) -> None:
        self._step += 1
        if self._next:
            self._next.cancel()
            self._next = None

    def _drop(self) -> None:
        self._drop_step()
        if self._expiry:
            self._expiry.cancel()
            self._expiry = None
