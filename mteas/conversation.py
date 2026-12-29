"""The short questions asked after an alert has been delivered.

It runs in its own thread and never touches the alert itself: nothing here can
delay, cancel or change what was sent. Questions are only asked when the backend
says it can store the answers (an older backend: nothing happens).

Each question is spoken, repeated once, then dropped quietly. Answers come from a
button (`answer`) or from the listener (`listening_token` + `heard`). A service the
person already named is sent as the "situation" answer and not asked about.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from typing import Callable, List, Optional

from . import messages

log = logging.getLogger("mteas.conversation")

ORDER = ("hurt", "situation")
NO_ANSWER = "no_answer"
ANSWER_S = 10.0                 # time to answer, counted after the question was spoken
HOLD_S = 8.0                    # extra time, at most, for words still being recognised
_FINAL = ("resolved", "false_alarm", "failed", "sending")   # "sending": a newer alert


def match_answer(question: str, phrase: Optional[str]) -> Optional[str]:
    words = set(re.findall(r"[a-z]+", (phrase or "").lower()))
    hits = [a for a, ws in messages.ANSWER_WORDS.get(question, {}).items() if words & set(ws)]
    return hits[0] if len(hits) == 1 else None


class Conversation:
    def __init__(self, client, voice, stop_event: Optional[threading.Event] = None,
                 blocked: Callable[[], bool] = lambda: False, answer_s: float = ANSWER_S,
                 tick: float = 0.1, retry_s: float = 2.0,
                 clock: Callable[[], float] = time.monotonic):
        self.client = client
        self.voice = voice
        self.stop_event = stop_event or threading.Event()
        self.blocked = blocked          # True while a countdown owns the speaker
        self.answer_s = answer_s
        self.tick = tick
        self.retry_s = retry_s
        self.clock = clock              # times the answer window
        self._lock = threading.RLock()
        self._sinks: List[Callable[[dict], None]] = []
        self._run = 0                   # bumps to end the current conversation
        self._event_id: Optional[int] = None
        self._asked: set = set()
        self._q: Optional[str] = None
        self._answer: Optional[str] = None
        self._open = False              # the answer window is open
        self._speaking = False
        self._reask = False
        self._captures = 0
        self._capturing: Optional[int] = None   # the listener's recording still being worked on
        self.senders: List[threading.Thread] = []

    # ------------------------------------------------------------ observers
    def on_change(self, sink: Callable[[dict], None]) -> None:
        self._sinks.append(sink)

    def _frame(self) -> dict:
        return {"type": "question", "q": self._q, "event_id": self._event_id if self._q else None}

    def snapshot(self) -> Optional[dict]:
        with self._lock:
            return self._frame() if self._q else None

    def _publish(self) -> None:
        with self._lock:
            msg = self._frame()
        for sink in list(self._sinks):
            try:
                sink(msg)
            except Exception:
                log.exception("question observer failed")

    # ---------------------------------------------------------------- inputs
    def on_alert(self, msg: dict) -> None:
        """Follower frames: start on delivery, stop when the alert is over. Never blocks."""
        status, event_id = msg.get("status"), msg.get("event_id")
        if msg.get("source") == "door":     # nobody raised it, so nobody is asked
            self.stop()
            return
        if status == "sent" and isinstance(event_id, int) and hasattr(self.client, "alert_status"):
            with self._lock:
                if event_id in self._asked:
                    return
                self._asked.add(event_id)
                self._run += 1
                run = self._run
            threading.Thread(target=self._talk, args=(run, event_id, msg.get("named")),
                             name="mteas-talk", daemon=True).start()
        elif status in _FINAL:
            self.stop()

    def stop(self) -> None:
        with self._lock:
            self._run += 1
            was, self._q, self._open = self._q, None, False
        if was:
            self._cut()
            self._publish()

    def answer(self, question: str, value: str) -> bool:
        """A button press or a recognised word. False if that is not being asked."""
        with self._lock:
            if question != self._q or self._answer or value not in messages.ANSWER_WORDS[question]:
                return False
            self._answer = value
        self._cut()
        return True

    def listening_token(self) -> Optional[tuple]:
        """Set while the microphone may be used for an answer (never while we speak)."""
        with self._lock:
            return (self._run, self._q) if self._q and self._open else None

    def heard(self, token: tuple, phrase: str) -> bool:
        with self._lock:
            if token != self.listening_token():
                return False
            value = match_answer(token[1], phrase)
            return bool(value) and self.answer(token[1], value)

    def capture_started(self) -> int:
        """The listener is recording an answer: do not repeat the question until it is done."""
        with self._lock:
            self._captures += 1
            self._capturing = self._captures
            return self._captures

    def capture_done(self, capture: int) -> None:
        with self._lock:
            if self._capturing == capture:
                self._capturing = None

    def interrupt(self) -> None:
        """Something more important is about to be said: stop, ask again afterwards."""
        with self._lock:
            if not self._q:
                return
            self._reask, self._open = True, False
        self._cut()

    def _cut(self) -> None:
        with self._lock:
            speaking, self._speaking = self._speaking, False
        if speaking and hasattr(self.voice, "stop"):
            self.voice.stop()

    # ------------------------------------------------------------- the talk
    def _alive(self, run: int) -> bool:
        return run == self._run and not self.stop_event.is_set()

    def _pause(self) -> None:
        self.stop_event.wait(self.tick)

    def _supported(self, run: int, event_id: int) -> Optional[dict]:
        for _ in range(3):
            if not self._alive(run):
                return None
            try:
                data = self.client.alert_status(event_id)
            except Exception:
                data = None
            if isinstance(data, dict):
                answers = data.get("answers")
                return answers if isinstance(answers, dict) else None   # None: older backend
            self.stop_event.wait(self.retry_s)
        return None

    def _talk(self, run: int, event_id: int, named: Optional[str] = None) -> None:
        try:
            have = self._supported(run, event_id)
            if have is None:
                return
            if named and have.get("situation") in (None, NO_ANSWER) and self._alive(run):
                self._send(event_id, "situation", named)
                have = {**have, "situation": named}
            for q in ORDER:
                if have.get(q) in (None, NO_ANSWER):
                    value = self._ask(run, event_id, q)
                    if value is None:
                        return
                    self._send(event_id, q, value)
            with self._lock:
                if not self._alive(run):
                    return
                self._q = None
            self._publish()
        except Exception:
            log.exception("conversation stopped")

    def _quiet_floor(self, run: int) -> bool:
        while self._alive(run) and (self.blocked() or getattr(self.voice, "busy", False)):
            self._pause()
        return self._alive(run)

    def _ask(self, run: int, event_id: int, q: str) -> Optional[str]:
        """The answer, NO_ANSWER after one repeat, or None if the alert is over."""
        with self._lock:
            if not self._alive(run):
                return None
            self._event_id, self._q, self._answer, self._open = event_id, q, None, False
        self._publish()
        said = 0                            # times the whole question was spoken (2 at most)
        while True:
            if not self._quiet_floor(run):
                return None
            with self._lock:
                if self._answer:
                    break
                speak = said < 2
                self._reask, self._speaking = False, speak
            if speak:
                self.voice.speak(messages.QUESTIONS[q], interrupt=False)
                if not self._quiet_floor(run):
                    return None
            with self._lock:
                self._speaking, self._capturing = False, None
                said += speak and not self._reask     # cut off half way does not count
                self._open = not self._reask and not self._answer
            self._window(run)
            with self._lock:
                self._open = False
                if self._answer or (said >= 2 and not (self._reask or self.blocked())):
                    break
        if not self._alive(run):
            return None
        return self._answer or NO_ANSWER

    def _window(self, run: int) -> None:
        """Wait for an answer; past the time limit only for a recording already under way."""
        end, held = self.clock() + self.answer_s, None
        while self._alive(run) and not (self._answer or self._reask or self.blocked()):
            now = self.clock()
            if now >= end:
                held = held or self._capturing
                if not held or self._capturing != held or now >= end + HOLD_S:
                    return
            self._pause()

    # ---------------------------------------------------------------- send
    def _send(self, event_id: int, q: str, value: str) -> None:
        """In the background, with a few retries; the next question does not wait."""
        def run():
            for attempt in range(4):
                try:
                    ok, retry = self.client.send_answer(event_id, q, value)
                except Exception:
                    ok, retry = False, False
                if ok or not retry or self.stop_event.wait(self.retry_s * (2 ** attempt)):
                    return
        t = threading.Thread(target=run, name="mteas-answer", daemon=True)
        self.senders = [s for s in self.senders if s.is_alive()] + [t]
        t.start()
