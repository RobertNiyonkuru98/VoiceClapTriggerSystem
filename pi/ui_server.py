"""Local WebSocket bridge: lets a web UI show and control the headless node.

    python -m pi.node ... --ui-port 8770        # ws://127.0.0.1:8770/ws

Design
  * `UiBridge` is transport-free: it OBSERVES the node (engine observer, the
    `mteas.node` log records, the spool count) and turns UI commands into calls
    on the node's existing public methods. It never changes the state machine,
    the countdown, the dispatch contract or the backend client's behaviour.
  * `UiServer` is a thin `websockets` transport (127.0.0.1 only, browser origins
    limited to http://localhost:* / http://127.0.0.1:*).
  * Device tokens are write-only: anything sent to the UI or logged is masked
    to its last 4 characters.
  * `test_alert` runs a PRIVATE, throw-away engine (own config copy, no-op
    logger, no observers, no client): it cannot reach the backend or the log.
"""
from __future__ import annotations

import asyncio
import copy
import json
import logging
import re
import threading
import time
from http import HTTPStatus
from typing import Any, Callable, Dict, List, Optional

from mteas.backend_client import BackendClient
from mteas.configuration import ConfigStore
from mteas.emergency_system import (SERVICES, EmergencySystem, STATE_CLAP, STATE_COUNTDOWN,
                                    STATE_IDLE, STATE_KEYWORD, STATE_MODIFIER)
from mteas.event_logger import EventLogger

log = logging.getLogger("mteas.ui")

ORIGIN_RE = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d{1,5})?$")
HOST_RE = re.compile(r"^(localhost|127\.0\.0\.1)(:\d{1,5})?$")
TERMINAL_HOLD_S = 3.0          # how long "sent"/"cancelled" stays visible

# UI config key -> Configuration attribute
CONFIG_KEYS = {
    "keyword": "keyword", "required_claps": "clap_pattern",
    "clap_window": "clap_window_seconds", "modifier_window": "modifier_window_seconds",
    "countdown_seconds": "countdown_seconds", "engine": "keyword_engine",
    "channel": "dispatch_channel", "backend_url": "backend_url",
    "mic": "mic_device_index", "quiet_alerts": "quiet_alerts",
    "live_listening": "live_listening", "help_three_times": "help_three_times",
    "watch_entry_seconds": "watch_entry_seconds", "watch_exit_seconds": "watch_exit_seconds",
}
# not to be changed while the door is watched (they could stop the alert)
LOCKED_WHILE_WATCHING = ("channel", "backend_url", "device_token",
                         "watch_entry_seconds", "watch_exit_seconds")
LEVEL_SCALE = 5000.0           # energy -> 0..1 (a guess, same scale as calibration)
LEVEL_INTERVAL_S = 0.1         # ~10 level frames per second
FAILED_HOLD_S = 15.0           # how long "that did not work" stays on screen
WINDOW_NAMES = ("keyword", "claps", "modifier", "idle")
CLAP_PROGRESS_RE = re.compile(r"^(\d+) clap\(s\) detected - need (\d+)")


def _level(e: float) -> float:
    return round(min(1.0, max(0.0, float(e) / LEVEL_SCALE)), 4)


def mask_token(token: Optional[str]) -> str:
    """Hide all but the last 4 characters ('' stays '')."""
    if not token:
        return ""
    return "*" * max(len(token) - 4, 0) + token[-4:] if len(token) > 4 else "*" * len(token)


def origin_allowed(origin: Optional[str]) -> bool:
    """No Origin header = non-browser client (allowed, still loopback-only)."""
    return origin is None or bool(ORIGIN_RE.match(origin))


def _num(v, lo, hi, typ):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError("must be a number")
    v = typ(v)
    if not lo <= v <= hi:
        raise ValueError(f"must be between {lo} and {hi}")
    return v


def _str(v, choices=None, maxlen=300):
    if not isinstance(v, str) or not v.strip() or len(v) > maxlen:
        raise ValueError("must be a non-empty string")
    v = v.strip()
    if choices and v not in choices:
        raise ValueError(f"must be one of {sorted(choices)}")
    return v


VALIDATORS: Dict[str, Callable[[Any], Any]] = {
    "keyword": lambda v: _str(v, maxlen=40).lower(),
    "required_claps": lambda v: _num(v, 1, 10, int),
    "clap_window": lambda v: _num(v, 1, 30, float),
    "modifier_window": lambda v: _num(v, 1, 30, float),
    "countdown_seconds": lambda v: _num(v, 1, 120, int),
    "engine": lambda v: _str(v, {"google", "vosk"}),
    "channel": lambda v: _str(v, {"simulated", "email", "backend"}),
    "backend_url": lambda v: _valid_url(v),
    "device_token": lambda v: _str(v, maxlen=200),
    "mic": lambda v: _mic(v),
    "quiet_alerts": lambda v: _bool(v),
    "live_listening": lambda v: _bool(v),
    "help_three_times": lambda v: _bool(v),
    "watch_entry_seconds": lambda v: _num(v, 10, 120, int),
    "watch_exit_seconds": lambda v: _num(v, 10, 180, int),
}


def _bool(v):
    if not isinstance(v, bool):
        raise ValueError("must be true or false")
    return v


def _mic(v):
    """UI mic id (string from list_mics, e.g. "3") -> PyAudio device index; None/"" = system default."""
    if v is None or (isinstance(v, str) and v.strip() in ("", "default")):
        return None
    if isinstance(v, bool) or not isinstance(v, (str, int)):
        raise ValueError("must be a device id")
    s = str(v).strip()
    if not re.fullmatch(r"\d{1,4}", s):
        raise ValueError("must be a device id (a whole number)")
    return int(s)


def _valid_url(v):
    v = _str(v, maxlen=300)
    if not re.match(r"^https?://[^\s/]+", v):
        raise ValueError("must start with http:// or https://")
    return v.rstrip("/")


class _NullLogger(EventLogger):
    """Event logger that writes nothing (used by the dry-run engine)."""
    def _append(self, entry: dict) -> None:       # noqa: D401
        pass


class _NodeLogTap(logging.Handler):
    """Observes the node's own log lines (backend result, heartbeat changes)."""
    def __init__(self, bridge: "UiBridge"):
        super().__init__(level=logging.INFO)
        self.bridge = bridge

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.bridge._on_node_log(record)
        except Exception:                          # never disturb the node
            pass


def default_mic_lister() -> List[dict]:
    import pyaudio
    pa = pyaudio.PyAudio()
    try:
        out = []
        for i in range(pa.get_device_count()):
            info = pa.get_device_info_by_index(i)
            if info.get("maxInputChannels", 0) > 0:
                out.append({"id": str(i), "name": str(info.get("name", f"device {i}"))})
        return out
    finally:
        pa.terminate()


def default_ambient_reader(cfg, on_level: Callable[[float], None]) -> List[float]:
    from mteas.clap_detector import block_energy
    from mteas.listener import PyAudioStream
    stream = PyAudioStream(cfg, getattr(cfg, "mic_device_index", None))
    try:
        ambient, t0 = [], time.time()
        while time.time() - t0 < 1.0:
            e = block_energy(stream.read(cfg.mic_block_size))
            ambient.append(e)
            on_level(e)
        return ambient
    finally:
        stream.close()


class UiBridge:
    def __init__(self, node, config_path: Optional[str] = None, *,
                 mic_lister: Callable[[], List[dict]] = default_mic_lister,
                 ambient_reader: Callable = default_ambient_reader,
                 client_factory: Callable[[str, str], Any] = None,
                 listener_factory: Optional[Callable[[], Any]] = None,
                 spool_poll_s: float = 5.0, link_poll_s: float = 10.0,
                 now: Callable[[], float] = time.monotonic):
        self.node = node
        self.config_path = config_path
        self.mic_lister = mic_lister
        self.ambient_reader = ambient_reader
        self.client_factory = client_factory or (lambda url, tok: BackendClient(url, tok))
        self.listener_factory = listener_factory
        self.spool_poll_s = spool_poll_s
        self.link_poll_s = link_poll_s
        self._now = now
        self._fb_lock = threading.Lock()           # live-feedback state (level / window / mic)
        self._level_last = -1e9
        self._level_peak = 0.0
        self._window: Optional[tuple] = None       # last published (name, key)
        self._mic_error: Optional[str] = None
        self._mic_names: Dict[str, str] = {}
        self._mic_sent: Optional[tuple] = None
        self._household: Optional[str] = None
        self._link_lock = threading.Lock()
        self._sinks: List[Callable[[dict], None]] = []
        self._sinks_lock = threading.Lock()
        self._lock = threading.RLock()
        self._ui_state = "idle"
        self._claps = 0
        self._countdown: Optional[int] = None
        self._countdown_total: Optional[int] = None
        self._category: Optional[str] = None
        self._service: Optional[str] = None        # whose sign the screen shows
        self._message = "Idle"
        self._hold_until = 0.0
        self._attempt: Optional[dict] = None       # what went wrong with a voice attempt
        self._link = "connecting"
        self._spool = 0
        self._stop = threading.Event()
        self._tap = _NodeLogTap(self)
        self._started = False
        self._busy = False                         # calibration in progress
        self._watch_key = (node.watch.state, node.watch.mode)
        self._status_seen: set = set()             # last connection and power written to the timeline
        self._outcomes: List[tuple] = []           # posted outcomes awaiting their "backend: ..." log line

    # ------------------------------------------------------------ lifecycle
    def start(self) -> None:
        if self._started:
            return
        self._started = True
        # Observe BEFORE the node's own observer: that one starts the POST thread, whose
        # "backend: ..." log line must find its outcome already queued here.
        self.node.system._observers.insert(0, self._on_engine)
        # Observation hooks for a Listener built by Node.run (or by "start" below).
        self.node.listener_hooks.update(self.listener_hooks())
        self.node.system.logger.on_log(self._on_logger)
        self.node.follower.on_change(self.publish)
        self.node.conversation.on_change(self.publish)
        self.node.quiet_sinks.append(self.publish)
        self.node.status_sinks.append(self._on_status)
        self.node.practice.on_change(self._on_practice)
        self.node.watch.on_change(self._on_watch)
        self.node.live.on_change(self.publish)
        self.node.live.has_screen = self.has_screen
        nl = logging.getLogger("mteas.node")
        if nl.getEffectiveLevel() > logging.INFO:     # the tap needs INFO records
            nl.setLevel(logging.INFO)
        nl.addHandler(self._tap)
        threading.Thread(target=self._spool_loop, name="ui-spool", daemon=True).start()
        threading.Thread(target=self._link_loop, name="ui-link", daemon=True).start()

    def close(self) -> None:
        self._stop.set()
        logging.getLogger("mteas.node").removeHandler(self._tap)

    # ------------------------------------------------------------ pub/sub
    def add_sink(self, sink: Callable[[dict], None]) -> None:
        with self._sinks_lock:
            self._sinks.append(sink)

    def remove_sink(self, sink) -> None:
        with self._sinks_lock:
            if sink in self._sinks:
                self._sinks.remove(sink)

    def has_screen(self) -> bool:
        with self._sinks_lock:
            return bool(self._sinks)

    def publish(self, msg: dict) -> None:
        with self._sinks_lock:
            sinks = list(self._sinks)
        for s in sinks:
            try:
                s(msg)
            except Exception:
                log.exception("ui sink failed")

    def _event(self, kind: str, text: str, data: Optional[dict] = None, reply=None) -> None:
        msg = {"type": "event", "ts": time.time(), "kind": kind, "text": text, "data": data or {}}
        (reply or self.publish)(msg)

    # ------------------------------------------------------------ snapshots
    def _listener_running(self) -> bool:
        lst = self.node.listener
        t = getattr(lst, "_thread", None)
        return bool(lst is not None and getattr(lst, "_running", False) and t is not None and t.is_alive())

    def state_msg(self) -> dict:
        with self._lock:
            st = self._ui_state
            if st == "idle" and self._listener_running():
                st = "listening"
            msg = {"type": "state", "state": st, "claps": self._claps,
                    "required": self.node.cfg.clap_pattern, "countdown": self._countdown,
                    "countdown_total": self._countdown_total,
                    "message": "Listening for the keyword" if st == "listening" and self._message == "Idle"
                   else self._message, "category": self._category}
            if self._service:
                msg["service"] = self._service
            return msg

    def link_msg(self) -> dict:
        return {"type": "link", "status": self._link, "household": self._household}

    def spool_msg(self) -> dict:
        return {"type": "spool", "count": self._spool}

    def config_msg(self) -> dict:
        c = self.node.cfg
        return {"type": "config", "config": {
            "keyword": c.keyword, "required_claps": c.clap_pattern, "clap_window": c.clap_window_seconds,
            "modifier_window": c.modifier_window_seconds, "countdown_seconds": c.countdown_seconds,
            "engine": c.speech_engine, "channel": c.dispatch_channel, "backend_url": c.backend_url,
            "mic": None if c.mic_device_index is None else str(c.mic_device_index),
            "quiet_alerts": c.quiet_alerts, "live_listening": c.live_listening,
            "help_three_times": c.help_three_times,
            "watch_entry_seconds": c.watch_entry_seconds, "watch_exit_seconds": c.watch_exit_seconds,
            "device_token_masked": mask_token(c.device_token)}}

    def snapshot(self) -> List[dict]:
        try:
            self._spool = self.node.client.pending()
        except Exception:
            pass
        frames = [self.state_msg(), self.link_msg(), self.spool_msg(), self.config_msg(), self._mic_snapshot()]
        link = self.node.connection_frame()
        extra = [link if link["status"] or link["can_cut"] else None,
                 self.node.power.frame() if self.node.power.fitted else None,
                 self.node.watch.frame() if self.node.watch.fitted else None,
                 self.node.practice.frame() if self.node.practice.active else None,
                 self._attempt,
                 self.node.follower.snapshot(), self.node.conversation.snapshot(),
                 {"type": "quiet", "on": True} if self.node.quiet else None,
                 self.node.live.snapshot()]
        return frames + [f for f in extra if f]

    # ---------------------------------------------------- live feedback
    def listener_hooks(self) -> dict:
        """Optional Listener callbacks (observation only). Pass as Listener(**hooks)."""
        return {"on_mic_level": self.on_level, "on_heard": self.on_heard, "on_window": self.on_window}

    def on_level(self, energy: float) -> None:
        """Listener mic level -> `level` frames, ~10/s (peak of the interval, so a clap is not averaged away)."""
        v = _level(energy)
        with self._fb_lock:
            self._level_peak = max(self._level_peak, v)
            t = self._now()
            if t - self._level_last < LEVEL_INTERVAL_S:
                return
            self._level_last = t
            peak, self._level_peak = self._level_peak, 0.0
        thr = None
        try:
            thr = _level(self.node.system.clap.threshold)
        except Exception:
            pass
        self.publish({"type": "level", "value": peak, "threshold": thr, "source": "mic"})

    def on_heard(self, stage: str, text: str, matched: bool) -> None:
        if stage not in ("keyword", "modifier") or not isinstance(text, str) or not text:
            return
        self.publish({"type": "heard", "stage": stage, "text": text[:120],
                      "matched": bool(matched), "ts": time.time()})

    def on_window(self, name: str, seconds_left: Optional[float]) -> None:
        if name not in WINDOW_NAMES:
            return
        left = None if (name == "idle" or seconds_left is None) else max(0.0, float(seconds_left))
        key = (name, None if left is None else (0 if left == 0 else int(left * 2) + 1))   # <= 2 frames/s; 0 = recognising
        with self._fb_lock:
            if self._window == key:
                return
            self._window = key
        self.publish({"type": "window", "name": name,
                      "seconds_left": None if left is None else round(left, 1)})

    def _mic_name(self) -> Optional[str]:
        idx = getattr(self.node.cfg, "mic_device_index", None)
        if idx is None:
            return "System default microphone"
        return self._mic_names.get(str(idx)) or f"Input device {idx}"

    def mic_msg(self) -> dict:
        n = self.node
        err = self._mic_error
        if self._listener_running():
            if err:
                gone = re.search(r"pyaudio|no module|no default input|invalid input device|no device", err, re.I)
                status = "unavailable" if gone else "error"
            else:
                status = "live"
        elif getattr(n, "simulate", False):
            status = "simulated"
        else:
            status = "unavailable"
        problem = self._speech_problem()
        if problem and status != "simulated":
            status, err = "no_speech", problem          # voice triggers are off
        msg = {"type": "mic", "status": status,
               "name": None if status == "simulated" else self._mic_name()}
        if status in ("error", "unavailable", "no_speech") and err:
            msg["detail"] = err[:300]
        return msg

    def _speech_problem(self) -> Optional[str]:
        """Set when the node's listener could not recognise speech."""
        fn = getattr(self.node.listener, "speech_problem", None)
        return fn() if fn else None

    def _mic_snapshot(self) -> dict:
        m = self.mic_msg()
        with self._fb_lock:
            self._mic_sent = (m["status"], m["name"], m.get("detail"))
        return m

    def _publish_mic_if_changed(self) -> None:
        m = self.mic_msg()
        key = (m["status"], m["name"], m.get("detail"))
        with self._fb_lock:
            if key == self._mic_sent:
                return
            self._mic_sent = key
        self.publish(m)

    # ------------------------------------------------------- observation
    def _set_attempt(self, stage: Optional[str], data: Optional[dict] = None) -> None:
        with self._lock:
            if stage is None and self._attempt is None:
                return
            msg = {"type": "attempt", "stage": stage}
            if stage:
                msg.update({k: data.get(k) for k in ("reason", "count", "required")})
            self._attempt = msg if stage else None
        self.publish(msg)
        if stage == "failed":
            timer = threading.Timer(FAILED_HOLD_S, self._expire_attempt, args=(msg,))
            timer.daemon = True
            timer.start()

    def _on_practice(self, msg: dict) -> None:
        self._set_attempt(None)           # what went wrong before is not part of this
        self.publish(msg)

    def _on_watch(self, msg: dict) -> None:
        self.publish(msg)
        key = (msg["state"], msg["mode"])
        if key != self._watch_key:             # the local timeline; nothing is sent anywhere
            self._watch_key = key
            text = {"off": "Watch is off", "arming": "Watch is starting", "armed": "Watching the door",
                    "entry": "Door opened while watched", "alerted": "Door alert raised"}[msg["state"]]
            self._event("watch", text, {"state": msg["state"], "mode": msg["mode"]})

    def _expire_attempt(self, msg: dict) -> None:
        if self._attempt is msg:
            self._set_attempt(None)

    def _set_state(self, state: str, message: str, **kw) -> None:
        with self._lock:
            self._ui_state = state
            self._message = message
            self._claps = kw.get("claps", self._claps if state in ("waiting_modifier", "countdown") else 0)
            self._countdown = kw.get("countdown")
            self._countdown_total = kw.get("total", self._countdown_total if state == "countdown" else None)
            if "category" in kw:
                self._category = kw["category"]
            elif state not in ("countdown", "sent", "cancelled"):
                self._category = None
            if state not in ("countdown", "sent", "cancelled"):
                self._service = None
            msg = self.state_msg()
        self.publish(msg)

    def _on_engine(self, name: str, d: dict) -> None:
        cfg = self.node.cfg
        practice = "Practice: " if d.get("practice") else ""
        if name in ("keyword", "countdown_start", "clap_ok", "repeat_ok"):
            self._set_attempt(None)
        elif name == "reset" and self._attempt and self._attempt["stage"] == "retry":
            self._set_attempt(None)
        if name == "retry":
            self._set_attempt("retry", d)
        elif name == "attempt_failed":
            self._set_attempt("failed", d)
            self._event("error", "That did not work - no alert was sent", {})
        elif name == "keyword":
            self._event("keyword", f"Keyword heard: {d.get('phrase')}", d)
        elif name == "clap_ok":
            self._claps = d.get("count", 0)
            self._event("clap", f"{d.get('count')} claps (need {d.get('required')})", d)
        elif name == "repeat_ok":
            self._claps = 0
            self._event("keyword", "Keyword heard three times", {})
            self._set_state("waiting_modifier", "Heard three times - say the category or stay silent")
        elif name == "clap_fail":
            self._event("clap", f"Only {d.get('count')} claps (need {d.get('required')})", d)
        elif name == "modifier":
            self._event("modifier", f"Modifier: {d.get('phrase') or '(none)'} -> {d.get('category') or 'general'}", d)
        elif name == "countdown_start":
            self._service = d.get("service")
            self._event("activation", practice + "Countdown started",
                        {"seconds": d.get("seconds"), "category": d.get("category"),
                         **({"practice": True} if practice else {})})
            self._set_state("countdown", "Alert in progress - press cancel", countdown=d.get("seconds"),
                            total=d.get("seconds"), category=d.get("category"), claps=self._claps)
        elif name == "countdown_tick":
            if self._ui_state == "countdown":
                self._set_state("countdown", "Alert in progress - press cancel", countdown=d.get("remaining"),
                                total=self._countdown_total, category=self._category, claps=self._claps)
        elif name in ("alert", "cancelled") and practice:
            # no outcome to wait for and nothing to hold: the practice frames say what happened
            self._event("cancelled" if name == "cancelled" else "activation",
                        "Practice: nothing was sent", {"practice": True, "over": True})
            self._set_state("idle", "Idle")
        elif name == "alert":
            ev = d.get("event", {})
            self._outcomes.append(("activated", ev.get("category")))
            self._hold("sent", "Sending your alert", ev.get("category"))   # not delivered yet
        elif name == "cancelled":
            self._outcomes.append(("cancelled", d.get("event", {}).get("category")))
            self._event("cancelled", "Emergency cancelled", {})
            self._hold("cancelled", "Cancelled", d.get("event", {}).get("category"))
            # "cancelled" is shown briefly; then an earlier, still active alert comes back
            if self.node.follower.snapshot():
                timer = threading.Timer(TERMINAL_HOLD_S, self._republish_alert)
                timer.daemon = True
                timer.start()
        elif name == "state":
            self._on_engine_state(d.get("state"))

    def _on_status(self, frame: dict) -> None:
        """Connection or power changed: show it and write it in the timeline."""
        self.publish(frame)
        key = (frame["type"], frame.get("status", frame.get("state")))
        if key in self._status_seen or key[1] in (None, "unknown"):
            return
        previous = next((k[1] for k in self._status_seen if k[0] == key[0]), None)
        self._status_seen = {k for k in self._status_seen if k[0] != key[0]} | {key}
        text = {("connection", "lost"): "Connection lost",
                ("connection", "ok"): "Connection is back" if previous == "lost" else None,
                ("power", "battery"): "Power is off - on battery",
                ("power", "battery_low"): "Battery low",
                ("power", "mains"): "Power is back" if previous else None}.get(key)
        if text:
            self._event(key[0], text, {"state": key[1]})

    def _republish_alert(self) -> None:
        alert = self.node.follower.snapshot()
        if alert:
            self.publish(alert)

    def _hold(self, state: str, message: str, category) -> None:
        self._hold_until = time.time() + TERMINAL_HOLD_S
        self._set_state(state, message, category=category)
        threading.Timer(TERMINAL_HOLD_S, self._release_hold).start()

    def _release_hold(self) -> None:
        if self._ui_state in ("sent", "cancelled") and time.time() >= self._hold_until - 0.01:
            self._set_state("idle", "Idle")

    def _on_engine_state(self, st: str) -> None:
        if st == STATE_IDLE:
            if time.time() < self._hold_until:
                return                              # keep "sent"/"cancelled" visible
            self._set_state("idle", "Idle")
        elif st == STATE_CLAP:
            self._hold_until = 0.0
            self._set_state("collecting_claps", "Keyword heard - clap now")
        elif st == STATE_MODIFIER:
            self._set_state("waiting_modifier", "Claps confirmed - say the category or stay silent",
                            claps=self._claps)
        elif st == STATE_KEYWORD:
            self._set_state("listening", "Listening")
        # STATE_COUNTDOWN is published by countdown_start (has the numbers)

    def _on_logger(self, entry: dict) -> None:
        if entry.get("type") == "error":
            self._event("error", str(entry.get("message", "error")), {})

    def _note_listener_status(self, msg: str) -> None:
        """Listener status lines ("2 clap(s) detected - need 2") -> live clap count (observation only)."""
        if msg.startswith("Listener error:"):
            self._mic_error = msg[len("Listener error:"):].split(" - retrying")[0].strip() or "error"
            self._publish_mic_if_changed()
        elif msg.startswith(("Calibrated threshold", "Using saved threshold")):
            self._mic_error = None
            self._publish_mic_if_changed()
        elif msg.startswith("Stopped listening"):
            self.on_window("idle", None)
            self._publish_mic_if_changed()
        m = CLAP_PROGRESS_RE.match(msg)
        if not m:
            return
        with self._lock:
            if self._ui_state != "collecting_claps":
                return
            self._claps = int(m.group(1))
            out = self.state_msg()
        self.publish(out)

    def _on_node_log(self, record: logging.LogRecord) -> None:
        msg = record.getMessage()
        if record.name == "mteas.node" and record.levelno == logging.INFO:
            self._note_listener_status(msg)
        if record.name == "mteas.node" and record.msg == "backend: %s":
            # the node POSTs both "activated" and "cancelled" records; only the first is an "alert sent"
            outcome, category = self._outcomes.pop(0) if self._outcomes else ("activated", None)
            if record.levelno >= logging.ERROR:
                self._event("error", f"Backend: {msg[9:]}", {"outcome": outcome})
            elif outcome == "activated":
                self._event("sent", f"Backend: {msg[9:]}", {"category": category, "outcome": outcome})
            self._refresh_spool()
            if record.levelno >= logging.ERROR or self._link != "linked":
                self._bg(self.refresh_link)  # the badge must not say Offline after an alert got through
        elif record.name == "mteas.node" and record.msg == "heartbeat: %s":
            self._set_link("linked" if record.levelno < logging.WARNING else "offline")

    def _set_link(self, status: str, household="keep") -> None:
        with self._link_lock:
            hh = self._household if household == "keep" else household
            if status == self._link and hh == self._household:
                return
            self._link, self._household = status, hh
            msg = self.link_msg()
        self.publish(msg)

    def refresh_link(self) -> None:
        """Ask the backend who this device is (GET /api/devices/me, read-only, no last_seen write)."""
        try:
            ok, info, text, code = self.node.client.whoami()
        except Exception:
            ok, info, text, code = False, None, "error", None
        if ok:
            name = (info or {}).get("household_name")
            self._set_link("linked", name if isinstance(name, str) and name else None)
        elif code == 401:
            self._set_link("offline", None)
        elif text == "unsupported":
            pass                      # older backend: link status stays driven by the node's heartbeat log
        else:
            self._set_link("offline")

    def _link_loop(self) -> None:
        while True:
            try:
                self.refresh_link()
            except Exception:
                log.exception("link refresh failed")
            # ask again soon while the server can not be reached, also when it was
            # lost in the middle of a long wait
            since = time.monotonic()
            while time.monotonic() - since < (self.link_poll_s if self._link == "linked"
                                              else min(self.link_poll_s, 10.0)):
                if self._stop.wait(min(self.link_poll_s, 1.0)):
                    return

    def _refresh_spool(self) -> None:
        try:
            n = self.node.client.pending()
        except Exception:
            return
        if n != self._spool:
            self._spool = n
            self.publish(self.spool_msg())

    def _spool_loop(self) -> None:
        while not self._stop.wait(self.spool_poll_s):
            self._refresh_spool()

    # ------------------------------------------------------------ commands
    def handle_message(self, raw, reply: Callable[[dict], None]) -> None:
        """Process one client frame. Never raises."""
        try:
            self._handle(raw, reply)
        except Exception as exc:                     # a bad frame must never crash the node
            log.exception("ui command failed")
            self._event("error", f"command failed: {type(exc).__name__}", {}, reply)

    def _handle(self, raw, reply) -> None:
        if isinstance(raw, (bytes, bytearray)):
            return self._event("error", "binary frames are not supported", {}, reply)
        try:
            msg = json.loads(raw)
        except (ValueError, TypeError):
            return self._event("error", "invalid JSON", {}, reply)
        if not isinstance(msg, dict) or not isinstance(msg.get("type"), str):
            return self._event("error", "message must be an object with a string 'type'", {}, reply)
        t = msg["type"]
        fn = getattr(self, "_cmd_" + t, None) if re.fullmatch(r"[a-z_]+", t) else None
        if fn is None:
            return self._event("error", f"unknown message type: {t[:40]}", {}, reply)
        fn(msg, reply)

    def _bg(self, fn, *args) -> None:
        threading.Thread(target=fn, args=args, daemon=True).start()

    def _cmd_cancel(self, msg, reply) -> None:
        self.node.cancel()

    def _cmd_button(self, msg, reply) -> None:
        # only the three known services; anything else is a plain HELP press
        service = msg.get("service")
        service = service if service in SERVICES else None
        silent = msg.get("silent") is True
        # "real" = the person said this is not practice (long press, or "This is real")
        press = self.node.real_help if msg.get("real") is True else self.node.button
        press(service, silent)

    def _cmd_practice(self, msg, reply) -> None:
        if not isinstance(msg.get("on"), bool):
            return self._event("error", "practice needs a boolean 'on'", {}, reply)
        if not msg["on"]:
            self.node.end_practice()
        elif not self.node.start_practice():
            self._event("error", "an alert is still open - practice later", {}, reply)

    # ----------------------------------------------------------- watch my home
    def _watch_reply(self, reply, error: Optional[str]) -> None:
        reply({"type": "watch_result", "ok": error is None, "error": error})

    def _cmd_watch_arm(self, msg, reply) -> None:
        self._watch_reply(reply, self.node.arm_watch(msg.get("mode"), msg.get("silent") is True))

    def _cmd_watch_disarm(self, msg, reply) -> None:
        self._watch_reply(reply, self.node.watch.disarm(msg.get("pin")))

    def _cmd_watch_pin(self, msg, reply) -> None:
        pin = msg.get("pin")
        if not isinstance(pin, str):
            return self._event("error", "watch_pin needs a 'pin' string", {}, reply)
        self._watch_reply(reply, self.node.watch.set_pin(pin, msg.get("old")))

    def _cmd_sim_door(self, msg, reply) -> None:
        sensor = self.node.watch.sensor
        if not getattr(sensor, "simulated", False):
            return self._event("error", "there is no demo door on this device", {}, reply)
        sensor.set(msg.get("door"))

    def _cmd_sim_power(self, msg, reply) -> None:
        source = self.node.power.source
        if not (getattr(source, "simulated", False) and source.set(msg.get("state"))):
            return self._event("error", "there is no demo power supply on this device", {}, reply)
        self.node.power.tick(hold=1)

    def _cmd_sim_network(self, msg, reply) -> None:
        if not (isinstance(msg.get("cut"), bool) and self.node.set_network_cut(msg["cut"])):
            self._event("error", "the internet can not be cut from this screen", {}, reply)

    def _cmd_false_alarm(self, msg, reply) -> None:
        if not self.node.false_alarm():
            self._event("error", "no delivered alert to mark as a false alarm", {}, reply)

    def _cmd_stop_listening(self, msg, reply) -> None:
        self.node.stop_listening()

    def _cmd_listening_shown(self, msg, reply) -> None:
        self.node.live.screen_shown(msg.get("session"))

    def _cmd_answer(self, msg, reply) -> None:
        q, value = msg.get("q"), msg.get("answer")
        if not (isinstance(q, str) and isinstance(value, str)
                and self.node.conversation.answer(q, value)):
            self._event("error", "that question is not being asked - answer ignored", {}, reply)

    def _cmd_quiet(self, msg, reply) -> None:
        if not isinstance(msg.get("on"), bool):
            return self._event("error", "quiet needs a boolean 'on'", {}, reply)
        self.node.set_quiet(msg["on"])

    # people around the home: the server holds the list, the screen only shows it
    def _people(self, reply, method="GET", path="", body=None) -> None:
        def run():
            data, error = self.node.client.household_people(method, path, body)
            reply({"type": "people", "ok": error is None, "error": error, **(data or {})})
        self._bg(self._guard(run, reply))

    def _cmd_people(self, msg, reply) -> None:
        self._people(reply)

    def _people_locked(self, reply) -> bool:
        """With a PIN, who is told can not be changed while the door is watched."""
        if not (self.node.watch.on is True and self.node.watch.pin_set is True):
            return False
        reply({"type": "people", "ok": False, "error": "Turn off the watch first."})
        return True

    def _cmd_people_add(self, msg, reply) -> None:
        if self._people_locked(reply):
            return
        person = msg.get("person")
        if not isinstance(person, dict):
            return self._event("error", "people_add needs a 'person' object", {}, reply)
        body = {k: person.get(k) for k in ("name", "phone", "relation", "share_address")}
        self._people(reply, "POST", "", body)

    def _cmd_people_remove(self, msg, reply) -> None:
        if self._people_locked(reply):
            return
        pid = msg.get("id")
        if isinstance(pid, bool) or not isinstance(pid, int) or pid < 1:
            return self._event("error", "people_remove needs an 'id'", {}, reply)
        self._people(reply, "DELETE", f"/{pid}")

    def _cmd_people_settings(self, msg, reply) -> None:
        if self._people_locked(reply):
            return
        body = {k: msg[k] for k in ("sector", "share_address_with_volunteers") if k in msg}
        self._people(reply, "PATCH", "/settings", body)

    def _cmd_get_config(self, msg, reply) -> None:
        reply(self.config_msg())

    def _cmd_start(self, msg, reply) -> None:
        def run():
            with self.node.listener_lock:
                if self._listener_running():
                    return
                if self.listener_factory:
                    lst = self.listener_factory()
                else:
                    from mteas.listener import Listener
                    lst = Listener(self.node.cfg, self.node.system, self.node.voice,
                                   on_status=self._listener_status, lock=self.node.lock,
                                   conversation=self.node.conversation, muted=self.node.listening_muted,
                                   audio_tap=self.node.live,
                                   **self.listener_hooks())
                self.node.listener = lst
                self._mic_error = None
                lst.start()
                self.publish(self.state_msg())
                self._publish_mic_if_changed()
        self._bg(self._guard(run, reply))

    def _listener_status(self, msg: str) -> None:
        log.info(msg)
        self._note_listener_status(msg)

    def _cmd_stop(self, msg, reply) -> None:
        def run():
            if self.node.listener is not None:
                self.node.listener.stop()
            self.publish(self.state_msg())
            self._publish_mic_if_changed()
        self._bg(self._guard(run, reply))

    def _guard(self, fn, reply):
        def run():
            try:
                fn()
            except Exception as exc:
                log.exception("ui background command failed")
                self._event("error", f"command failed: {type(exc).__name__}", {}, reply)
        return run

    def _cmd_simulate(self, msg, reply) -> None:
        # Same scripted run as `pi.node --simulate`; goes through the REAL engine
        # (so a real alert is posted if the countdown is not cancelled).
        n = self.node
        with n.lock:
            n.system.inject_keyword(n.cfg.keyword)
            n.system.inject_claps(n.cfg.clap_pattern)
            n.system.inject_modifier("fire")

    def _cmd_inject_keyword(self, msg, reply) -> None:
        phrase = msg.get("phrase")
        if not isinstance(phrase, str) or not phrase.strip() or len(phrase) > 80:
            return self._event("error", "inject_keyword needs a 'phrase' string", {}, reply)
        with self.node.lock:
            if self.node.system.alert.is_active():
                return self._event("error", "countdown running - ignored", {}, reply)
            self.node.system.inject_keyword(phrase.strip())

    def _cmd_inject_claps(self, msg, reply) -> None:
        c = msg.get("count")
        if isinstance(c, bool) or not isinstance(c, int) or not 0 <= c <= 20:
            return self._event("error", "inject_claps needs integer 'count' 0..20", {}, reply)
        with self.node.lock:
            if self.node.system.state != STATE_CLAP or self.node.system.alert.is_active():
                return self._event("error", "not waiting for claps - ignored", {}, reply)
            self.node.system.inject_claps(c)

    def _cmd_inject_modifier(self, msg, reply) -> None:
        phrase = msg.get("phrase")
        if phrase is not None and (not isinstance(phrase, str) or len(phrase) > 80):
            return self._event("error", "inject_modifier 'phrase' must be a string", {}, reply)
        with self.node.lock:
            if self.node.system.state != STATE_MODIFIER or self.node.system.alert.is_active():
                return self._event("error", "not waiting for a modifier - ignored", {}, reply)
            self.node.system.inject_modifier(phrase)

    def _save_config(self, reply) -> None:
        try:
            if self.config_path:
                self.node.store.save(self.config_path)
        except OSError as exc:
            self._event("error", f"config applied but not saved: {exc.strerror or 'io error'}", {}, reply)

    def _cmd_set_config(self, msg, reply) -> None:
        new = msg.get("config")
        if not isinstance(new, dict):
            return self._event("error", "set_config needs a 'config' object", {}, reply)
        clean, problems = {}, []
        for k, v in new.items():
            if k == "device_token_masked":
                continue                                  # echo of what we sent: ignore
            if k not in VALIDATORS:
                problems.append(f"{k}: not editable")
                continue
            try:
                clean[k] = VALIDATORS[k](v)
            except ValueError as exc:
                problems.append(f"{k}: {exc}")
        if problems:
            return self._event("error", "config rejected - " + "; ".join(problems), {}, reply)
        n = self.node
        if clean.get("live_listening") is False:          # off takes effect at once, always
            n.cfg.live_listening = False
            n.live.stop("setting_off")
            if set(clean) == {"live_listening"}:          # saved even during a countdown
                with n.lock:
                    self._save_config(reply)
                return self.publish(self.config_msg())
        with n.lock:
            # the screen's Settings form sends every field, so only a changed one counts
            current = self.config_msg()["config"]
            if n.watch.on and any(k in LOCKED_WHILE_WATCHING and
                                  (k == "device_token" or v != current.get(k)) for k, v in clean.items()):
                return self._event("error", "turn off the watch first", {}, reply)
            if n.system.alert.is_active():
                return self._event("error", "cannot change config during a countdown", {}, reply)
            cfg = n.cfg
            for k, v in clean.items():
                if k == "device_token":
                    cfg.device_token = v
                    n.client.device_token = v
                elif k == "mic":
                    cfg.mic_device_index = v
                else:
                    if k == "engine":
                        cfg.choose_engine(v)          # choosing google is the opt-in
                    else:
                        setattr(cfg, CONFIG_KEYS[k], v)
                    if k == "backend_url":
                        n.client.base_url = v.rstrip("/")
                    elif k == "keyword":
                        n.system.keyword.keyword = v
                    elif k == "engine":
                        n.system.keyword.engine = v
            if "countdown_seconds" in clean:
                n.system.alert.countdown_seconds = clean["countdown_seconds"]
            self._save_config(reply)
        n.watch.publish()
        self.publish(self.config_msg())
        self.publish(self.state_msg())
        if "quiet_alerts" in clean:
            n.publish_quiet()
        if "mic" in clean:
            self._publish_mic_if_changed()
        if "device_token" in clean or "backend_url" in clean:
            self._bg(self.refresh_link)

    def _cmd_list_mics(self, msg, reply) -> None:
        def run():
            try:
                devices = self.mic_lister()
            except Exception as exc:
                self._event("error", f"cannot list microphones: {type(exc).__name__}", {}, reply)
                devices = []
            for d in devices:
                if isinstance(d, dict) and "id" in d and "name" in d:
                    self._mic_names[str(d["id"])] = str(d["name"])
            reply({"type": "mics", "devices": devices})
        self._bg(run)

    def _cmd_calibrate(self, msg, reply) -> None:
        def run():
            if self._listener_running():
                reply({"type": "calibration", "status": "error", "threshold": None})
                return self._event("error", "stop listening before calibrating", {}, reply)
            if self._busy:
                return self._event("error", "calibration already running", {}, reply)
            self._busy = True
            try:
                reply({"type": "calibration", "status": "started", "threshold": None})
                ambient = self.ambient_reader(
                    self.node.cfg, lambda e: self.publish({"type": "level", "value": _level(e), "threshold": None,
                                            "source": "calibration"}))
                with self.node.lock:
                    thr = self.node.system.clap.calibrate(ambient)
                    self.node.cfg.threshold = thr
                reply({"type": "calibration", "status": "done", "threshold": int(thr)})
            except Exception as exc:
                reply({"type": "calibration", "status": "error", "threshold": None})
                self._event("error", f"calibration failed: {type(exc).__name__}", {}, reply)
            finally:
                self._busy = False
        self._bg(run)

    def _cmd_link_check(self, msg, reply) -> None:
        url, tok = msg.get("backend_url"), msg.get("device_token")
        try:
            url, tok = VALIDATORS["backend_url"](url), VALIDATORS["device_token"](tok)
        except ValueError as exc:
            return reply({"type": "link_result", "ok": False, "household": None, "error": f"invalid input: {exc}"})

        def run():
            try:
                ok, info, text, _code = self.client_factory(url, tok).whoami()
            except Exception as exc:
                ok, info, text = False, None, f"error ({type(exc).__name__})"
            name = (info or {}).get("household_name") if ok else None
            reply({"type": "link_result", "ok": bool(ok), "household": name if isinstance(name, str) else None,
                   "error": None if ok else text})
        self._bg(run)

    def _cmd_test_alert(self, msg, reply) -> None:
        self._bg(self._guard(lambda: reply(self.run_dry_run()), reply))

    def run_dry_run(self) -> dict:
        """Full keyword->claps->modifier->countdown->alert pass on an isolated engine.
        No client, no observers, no log file: nothing can leave the process."""
        cfg = copy.deepcopy(self.node.cfg)
        cfg.countdown_seconds = 2
        cfg.device_token = ""
        store = ConfigStore(profiles={"dryrun": cfg}, active="dryrun")
        seen: List[str] = []
        system = EmergencySystem(store, _NullLogger("/dev/null"), dispatch_fn=None)
        system.on(lambda name, d: seen.append(name))
        system.inject_keyword(cfg.keyword)
        system.inject_claps(cfg.clap_pattern)
        system.inject_modifier("fire")
        for _ in range(cfg.countdown_seconds + 1):
            if not system.alert.is_active():
                break
            system.tick_countdown()
        ok = "alert" in seen
        return {"type": "test_result", "ok": ok,
                "detail": ("Dry run OK: keyword, claps, modifier, countdown and alert all fired. "
                           "Nothing was sent to the backend.") if ok else
                "Dry run failed: the engine did not reach the alert step."}


class UiServer:
    """Runs the websocket endpoint on a background asyncio loop."""

    def __init__(self, bridge: UiBridge, port: int = 8770, host: str = "127.0.0.1"):
        if host != "127.0.0.1":
            raise ValueError("the UI bridge only binds to 127.0.0.1")
        self.bridge, self.port, self.host = bridge, port, host
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self._stop_fut: Optional[asyncio.Future] = None
        self.error: Optional[BaseException] = None

    def start(self, timeout: float = 5.0) -> None:
        self.bridge.start()
        self._thread = threading.Thread(target=self._run, name="mteas-ui", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout) or self.error:
            raise RuntimeError(f"UI server failed to start: {self.error}")

    def stop(self) -> None:
        if self._loop and self._stop_fut:
            self._loop.call_soon_threadsafe(lambda: self._stop_fut.done() or self._stop_fut.set_result(None))
        if self._thread:
            self._thread.join(timeout=5)
        self.bridge.close()

    def _run(self) -> None:
        try:
            asyncio.run(self._main())
        except BaseException as exc:
            self.error = exc
            self._ready.set()
            log.error("UI server stopped: %s", type(exc).__name__)

    async def _main(self) -> None:
        from websockets.asyncio.server import serve
        self._loop = asyncio.get_running_loop()
        self._stop_fut = self._loop.create_future()
        async with serve(self._handler, self.host, self.port, process_request=self._guard,
                         max_size=64 * 1024, ping_interval=20) as server:
            if self.port == 0:
                self.port = server.sockets[0].getsockname()[1]
            log.info("UI bridge on ws://%s:%d/ws", self.host, self.port)
            self._ready.set()
            await self._stop_fut

    @staticmethod
    def _guard(connection, request):
        if not origin_allowed(request.headers.get("Origin")):
            return connection.respond(HTTPStatus.FORBIDDEN, "origin not allowed\n")
        if not HOST_RE.match(request.headers.get("Host", "")):
            return connection.respond(HTTPStatus.FORBIDDEN, "host not allowed\n")
        if request.path.split("?")[0] != "/ws":
            return connection.respond(HTTPStatus.NOT_FOUND, "use /ws\n")
        return None

    async def _handler(self, ws) -> None:
        from websockets.exceptions import ConnectionClosed
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue(maxsize=500)

        def put(msg: dict) -> None:                    # may be called from any thread
            def _p():
                try:
                    queue.put_nowait(msg)
                except asyncio.QueueFull:
                    pass
            loop.call_soon_threadsafe(_p)

        for m in self.bridge.snapshot():
            queue.put_nowait(m)
        self.bridge.add_sink(put)

        async def pump():
            try:
                while True:
                    await ws.send(json.dumps(await queue.get()))
            except ConnectionClosed:
                pass                # the reader below sees the same close
        task = asyncio.ensure_future(pump())
        try:
            async for raw in ws:
                self.bridge.handle_message(raw, put)
        except ConnectionClosed as exc:  # a tab closed or reloaded: a normal disconnect
            log.debug("UI client disconnected: %s", exc)
        finally:
            task.cancel()
            self.bridge.remove_sink(put)
