"""Can the device reach the server? Says so once when it is lost and once when it returns.

"No internet" and "server down" look the same from the home and mean the same to
the person there, so there is one state for both.
"""
from __future__ import annotations

import logging
import threading
from typing import Callable, List, Optional

log = logging.getLogger("mteas.connection")

FAILS_TO_LOSE = 2       # one missed beat is a blip, not a lost connection


class ConnectionWatch:
    def __init__(self):
        self.status: Optional[str] = None          # None = not known yet, "ok", "lost"
        self.fails = 0
        self._sinks: List[Callable[[str, Optional[str]], None]] = []    # (new, previous)
        self._lock = threading.Lock()

    def on_change(self, sink) -> None:
        self._sinks.append(sink)

    def report(self, reachable: bool, certain: bool = False) -> None:
        """`certain`: an alert already failed all its retries, no second proof needed."""
        with self._lock:
            self.fails = 0 if reachable else self.fails + 1
            new = "ok" if reachable else ("lost" if certain or self.fails >= FAILS_TO_LOSE else self.status)
            if new == self.status:
                return
            previous, self.status = self.status, new
        log.log(logging.INFO if new == "ok" else logging.WARNING, "connection: %s", new)
        for sink in list(self._sinks):
            try:
                sink(new, previous)
            except Exception:
                log.exception("connection observer failed")
