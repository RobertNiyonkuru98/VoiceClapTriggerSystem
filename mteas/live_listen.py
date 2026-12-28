"""Live listening: home -> accepting responder, one way, off unless the household opts in.

The device is the authority on when its microphone may be heard. A server can only
*ask* (a "listen" flag in the alert status); audio flows only while ALL of these hold:

  * the household turned it on on this device (`live_listening`),
  * the followed alert is this one and a responder has accepted it,
  * a screen on this device is showing "A responder can hear you" (confirmed every
    second), so a node without a screen never sends audio,
  * no quiet mode, the household has not pressed "Stop listening to me" for this
    alert, and the alert has used less than 5 minutes in total.

Audio is 16 kHz mono 16-bit PCM in 100 ms frames. It is taken from the listener's
own microphone stream, never stored, and dropped (not queued) when it can not be sent.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from array import array
from collections import deque
from typing import Callable, List, Optional

from . import messages

log = logging.getLogger("mteas.live")

RATE = 16000
FRAME_BYTES = RATE // 10 * 2          # 100 ms
QUEUE_FRAMES = 5                      # half a second, then the oldest is dropped
MAX_SECONDS = 300                     # per alert, all sessions together
SCREEN_SHOW_S = 5.0                   # time the screen has to show the sign
SCREEN_STALE_S = 3.0
SERVER_SILENT_S = 6.0
PING_S = 2.0
PATH = "/ws/listen/device"


class Resampler:
    """Any input rate -> 16 kHz by averaging (enough for speech)."""

    def __init__(self, rate: int):
        self.ratio = rate / RATE
        self.pos = 0.0
        self.buf = array("h")

    def feed(self, data: bytes) -> bytes:
        self.buf.frombytes(data[:len(data) - len(data) % 2])
        out = array("h")
        while self.pos + self.ratio <= len(self.buf):
            a, b = int(self.pos), int(self.pos + self.ratio)
            out.append(sum(self.buf[a:b]) // (b - a) if b > a else self.buf[a])
            self.pos += self.ratio
        used = int(self.pos)
        del self.buf[:used]
        self.pos -= used
        return out.tobytes()


def websocket_url(base_url: str) -> str:
    return "ws" + base_url.rstrip("/")[4:] + PATH if base_url.startswith("http") else ""


def _connect(url: str):
    from websockets.sync.client import connect      # missing package = no live listening
    return connect(url, open_timeout=5, close_timeout=1, max_size=4096)


class _Session:
    def __init__(self, event_id: int, rate: int):
        self.id = uuid.uuid4().hex
        self.event_id = event_id
        self.stop = threading.Event()
        self.reason: Optional[str] = None
        self.shown_at: Optional[float] = None
        self.capturing = False
        self.frames: deque = deque(maxlen=QUEUE_FRAMES)
        self.resampler = Resampler(rate)
        self.pending = b""


class LiveListen:
    def __init__(self, cfg, client, say: Callable[[str], None], *,
                 quiet: Callable[[], bool], accepted: Callable[[int], bool],
                 has_mic: Callable[[], bool], connect: Callable = _connect,
                 clock: Callable[[], float] = time.monotonic, max_seconds: float = MAX_SECONDS):
        self.cfg = cfg
        self.client = client
        self.say = say
        self.quiet = quiet
        self.accepted = accepted
        self.has_mic = has_mic
        self.has_screen: Callable[[], bool] = lambda: False     # the UI bridge sets this
        self.connect = connect
        self.clock = clock
        self.max_seconds = max_seconds
        self._lock = threading.RLock()
        self._session: Optional[_Session] = None
        self._used: dict = {}
        self._blocked: set = set()
        self._sinks: List[Callable[[dict], None]] = []

    # ------------------------------------------------------------ observers
    def on_change(self, sink: Callable[[dict], None]) -> None:
        self._sinks.append(sink)

    def _publish(self, msg: dict) -> None:
        for sink in list(self._sinks):
            try:
                sink(msg)
            except Exception:
                log.exception("live listening observer failed")

    def snapshot(self) -> Optional[dict]:
        with self._lock:
            s = self._session
            if s is None or s.stop.is_set():
                return None
            return {"type": "listening", "on": True, "session": s.id}

    # ------------------------------------------------------------- consent
    def available(self, event_id) -> bool:
        """May a responder be offered "Listen" for this alert right now?"""
        # no lock: these callbacks take other locks, and stop() is called under them
        return (self.cfg.live_listening is True and not self.quiet()
                and event_id not in self._blocked
                and self._used.get(event_id, 0.0) < self.max_seconds
                and self.accepted(event_id) and self.has_screen() and self.has_mic())

    def on_status(self, event_id: int, data: dict) -> None:
        """Each alert status from the server; "listen" = a responder pressed Listen."""
        if data.get("listen") is not True or not self.available(event_id):
            return
        with self._lock:
            if self._session is not None or event_id in self._blocked:
                return
            session = self._session = _Session(event_id, self.cfg.mic_sample_rate)
        threading.Thread(target=self._run, args=(session,), name="mteas-live", daemon=True).start()

    def screen_shown(self, session_id) -> None:
        with self._lock:
            s = self._session
            if s is not None and s.id == session_id:
                s.shown_at = self.clock()

    # ---------------------------------------------------------------- stop
    def stop(self, reason: str) -> None:
        """Stop now: no further audio is taken or sent once this returns."""
        with self._lock:
            s = self._session
            if s is None or s.stop.is_set():
                return
            s.capturing = False
            s.frames.clear()
            s.pending = b""
            s.reason = reason
            s.stop.set()
        self._publish({"type": "listening", "on": False})
        log.info("live listening stopped (%s)", reason)

    def stop_by_household(self, event_id: Optional[int] = None) -> None:
        """"Stop listening to me": also refuses any further request for this alert."""
        with self._lock:
            for eid in (event_id, self._session.event_id if self._session else None):
                if eid is not None:
                    self._blocked.add(eid)
        self.stop("household")

    # --------------------------------------------------------------- audio
    def tapping(self) -> bool:
        s = self._session
        return s is not None and s.capturing

    def feed(self, data: bytes) -> None:
        """Every block the listener reads. Ignored (not kept) unless audio may flow."""
        with self._lock:
            s = self._session
            if s is None or not s.capturing:
                return
            s.pending += s.resampler.feed(data)
            while len(s.pending) >= FRAME_BYTES:
                s.frames.append(s.pending[:FRAME_BYTES])
                s.pending = s.pending[FRAME_BYTES:]

    # ------------------------------------------------------------- session
    def _why_stop(self, s: _Session) -> Optional[str]:
        if self.cfg.live_listening is not True:
            return "setting_off"
        if self.quiet():
            return "quiet"
        if s.event_id in self._blocked:
            return "household"
        if not self.accepted(s.event_id):
            return "closed"
        if not self.has_mic():
            return "mic_lost"
        if s.shown_at is None or self.clock() - s.shown_at > SCREEN_STALE_S or not self.has_screen():
            return "screen_lost"
        return None

    def _run(self, s: _Session) -> None:
        ws = None
        started = None
        try:
            # the sign is up (and said) before any audio can leave
            self._publish({"type": "listening", "on": True, "session": s.id})
            end = self.clock() + SCREEN_SHOW_S
            while s.shown_at is None:
                if self.clock() > end:
                    return self.stop("screen_lost")
                if s.stop.wait(0.05):
                    return
            reason = self._why_stop(s)
            if reason:
                return self.stop(reason)
            self.say(messages.LISTENING)
            url = websocket_url(self.client.base_url)
            ws = self.connect(url)
            ws.send(json.dumps({"type": "auth", "token": self.client.device_token,
                                "event_id": s.event_id}))
            heard = sent = self.clock()
            while not s.stop.is_set():
                reason = self._why_stop(s)
                now = self.clock()
                if started is not None and self._used.get(s.event_id, 0.0) + now - started >= self.max_seconds:
                    reason = "time_limit"
                if now - heard > SERVER_SILENT_S:
                    reason = "lost"
                if reason:
                    return self.stop(reason)
                try:
                    msg = json.loads(ws.recv(timeout=0.05))
                    heard = self.clock()
                    if msg.get("type") == "end":
                        return self.stop("server")
                    if msg.get("type") == "go" and started is None:
                        with self._lock:
                            if not s.stop.is_set():
                                s.capturing = True
                                started = self.clock()
                                log.info("live listening started")
                except TimeoutError:
                    pass
                while s.capturing and s.frames:
                    try:
                        frame = s.frames.popleft()
                    except IndexError:          # stop() just cleared the queue
                        break
                    ws.send(frame)
                if self.clock() - sent >= PING_S:
                    ws.send(json.dumps({"type": "ok"}))
                    sent = self.clock()
        except Exception as exc:                # old backend, no network, no package
            log.debug("live listening failed: %s", type(exc).__name__)
            self.stop("lost")
        finally:
            self.stop("server")                 # no-op if already stopped
            if started is not None:
                with self._lock:
                    self._used[s.event_id] = self._used.get(s.event_id, 0.0) + self.clock() - started
            if ws is not None:
                try:
                    ws.send(json.dumps({"type": "stop", "reason": s.reason}))
                except Exception:
                    pass
                try:
                    ws.close()
                except Exception:
                    pass
            with self._lock:
                if self._session is s:
                    self._session = None
