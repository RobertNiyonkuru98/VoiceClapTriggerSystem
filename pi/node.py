"""MTEAS wall node - headless always-on device (Raspberry Pi / any Linux box).

    python -m pi.node --backend-url https://... --device-token dev_xxx

Chain: mic -> keyword -> claps -> modifier -> countdown (spoken, CANCEL button)
       -> POST /api/dispatch (retries + offline spool).

Options come from flags, then env vars, then mteas_config.json:
    MTEAS_BACKEND_URL, MTEAS_DEVICE_TOKEN, MTEAS_VOICE_LANGUAGE
GPIO (cancel button / LED) needs `gpiozero`; without it use --no-gpio (or press
Enter in the terminal to cancel). `--simulate` skips the mic and runs one
scripted emergency, handy for testing the backend path. It is silent unless
`--ui-port` is also given (then prompts are spoken, unless `--no-voice`).
"""
from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import threading
import time
import uuid

from mteas import messages
from mteas.backend_client import BackendClient
from mteas.backup import BackupSms, SimulatedGsmModem
from mteas.configuration import ConfigStore
from mteas.connection import ConnectionWatch
from mteas.conversation import Conversation
from mteas.dispatch import build_dispatch, format_dispatch
from mteas.emergency_system import SERVICES, STATE_CLAP, STATE_MODIFIER, EmergencySystem
from mteas.event_logger import EventLogger
from mteas.followup import FINAL, FOLLOW_S, AlertFollower
from mteas.keyword_detector import KeywordDetector
from mteas.listener import Listener
from mteas.live_listen import LiveListen
from mteas.power import POLL_S as POWER_POLL_S, BrokenPower, GpioPower, PowerMonitor, SimPower
from mteas.practice import Practice
from mteas.voice import QuietVoice, SilentVoice, Voice
from mteas.watch import TICK_S, BrokenDoor, GpioDoor, SimDoor, Watch

log = logging.getLogger("mteas.node")

# A second or two of holding, so that a knock or a passing elbow does nothing.
HELP_HOLD_S = 2.0           # HELP button held this long leaves practice and sends
SILENT_HOLD_S = 1.5         # the silent button must be held this long at all
CONTACTS_EVERY_S = 600.0    # how often the backup numbers are copied from the server


class Node:
    def __init__(self, store: ConfigStore, client: BackendClient, voice, log_path: str,
                 door=None, watch_path: str | None = None, power=None,
                 contacts_path: str | None = None, modem=None):
        self.store = store
        self.cfg = store.current
        self.client = client
        self._quiet_choice: tuple | None = None     # (on, when): the person's choice for this alert
        self.quiet_sinks: list = []
        self.voice = QuietVoice(voice, lambda: self.quiet)
        self.lock = threading.RLock()          # guards the (non thread-safe) engine
        self.stop_event = threading.Event()
        self.led = None
        self.follower = AlertFollower(client, self._say, stop_event=self.stop_event)
        self.conversation = Conversation(client, self.voice, stop_event=self.stop_event,
                                         blocked=lambda: self.system.alert.is_active())
        self.follower.on_change(self._on_alert_change)
        self.follower.on_change(self.conversation.on_alert)
        self.live = LiveListen(
            self.cfg, client, lambda line: self.voice.speak(line, interrupt=False),
            quiet=lambda: self.quiet, accepted=self._accepted,
            has_mic=lambda: bool(getattr(self.listener, "has_stream", False)))
        self.follower.on_poll = self.live.on_status
        self.practice = Practice(lambda line, interrupt=True: self.voice.speak(line, interrupt=interrupt),
                                 lambda: self.end_practice())
        self._practice_silent = False               # quiet was chosen by a rehearsed silent press
        self._silent_holds = 0
        self.watch = Watch(door, watch_path, self._watch_say, self._door_alert,
                           entry_s=lambda: self.cfg.watch_entry_seconds,
                           exit_s=lambda: self.cfg.watch_exit_seconds)
        client.listen_allowed = self.live.available
        client.on_delivered = self._on_delivered
        client.on_rejected = self._on_rejected
        self.connection = ConnectionWatch()
        self.connection.on_change(self._on_connection)
        self.power = PowerMonitor(power)
        self.power.on_change(self._on_power)
        client.power_state = lambda: self.power.state if self.power.state != "unknown" else None
        self.backup = BackupSms(modem or SimulatedGsmModem(), contacts_path,
                                token=lambda: self.client.device_token)
        client.on_people = lambda people: self.backup.remember(people=people)
        self.status_sinks: list = []           # connection and power frames (UI bridge)
        self.sim_network = False               # demo: the screen may cut the internet
        self._beat_now = threading.Event()     # send a heartbeat without waiting
        self._contacts_due = 0.0
        logger = EventLogger(log_path)
        kd = KeywordDetector(self.cfg.keyword, self.cfg.speech_engine)
        self.system = EmergencySystem(store, logger, keyword_detector=kd)
        self.system.on(self._on_event)
        self.listener: Listener | None = None
        self.listener_lock = threading.Lock()  # only one listener: two would say every line twice
        self._posts: list[threading.Thread] = []
        self.simulate = False                  # True = no microphone (set by run)
        self.listener_hooks: dict = {}         # optional observation callbacks (UI bridge fills it)
        self.serve_ui = False                  # True when the UI bridge is up (set by main)
        self.flush_interval = 30.0
        self.heartbeat_interval = 15.0         # a lost connection is noticed within ~20 s

    def _say(self, text: str, interrupt: bool = True) -> None:
        self.conversation.interrupt()          # status speech comes before questions
        self.voice.speak(text, interrupt=interrupt)

    # ------------------------------------------------- connection and power
    def connection_frame(self) -> dict:
        return {"type": "connection", "status": self.connection.status,
                "can_cut": self.sim_network,
                "cut": getattr(self.client, "cut", False) is True}

    def _status(self, frame: dict) -> None:
        for sink in list(self.status_sinks):
            sink(frame)

    def _on_connection(self, status: str, previous) -> None:
        self._status(self.connection_frame())
        if status == "lost":
            # an alert saved just now has already been said as "no connection"
            self._announce(messages.CONNECTION_LOST,
                           lambda: self.connection.status == "lost"
                           and (self.follower.snapshot() or {}).get("status") != "queued")
        else:
            self._contacts_due = 0.0
            self._beat_now.set()
            if previous == "lost":
                threading.Thread(target=self._flush_now, daemon=True).start()   # send what waited
                self._announce(messages.CONNECTION_BACK, lambda: self.connection.status == "ok")

    def _on_power(self, state: str, previous: str) -> None:
        self._status(self.power.frame())
        self._beat_now.set()                   # responders should know at once
        line = {"battery": messages.ON_BATTERY, "battery_low": messages.BATTERY_LOW}.get(state)
        if state == "mains" and previous in ("battery", "battery_low"):
            line = messages.POWER_BACK
        if line:
            self._announce(line, lambda: self.power.state == state)

    def _busy_listening(self) -> bool:
        """Someone is in the middle of raising or rehearsing an alert: do not talk over it."""
        return (self.system.alert.is_active() or self.practice.active
                or self.system.state in (STATE_CLAP, STATE_MODIFIER))

    def _announce(self, line: str, still_true) -> None:
        def run():
            while self._busy_listening():
                if self.stop_event.wait(0.5):
                    return
            if still_true():
                self.voice.speak(line, interrupt=False)
        threading.Thread(target=run, daemon=True).start()

    def set_network_cut(self, cut: bool) -> bool:
        """Demo only (--sim-network): behave as if the internet were gone."""
        if not self.sim_network:
            return False
        self.client.cut = bool(cut)
        self._beat_now.set()
        self._status(self.connection_frame())
        return True

    def refresh_contacts(self) -> None:
        """Copy the household's name and trusted numbers while the server is there."""
        if not hasattr(self.client, "household_people"):
            return
        ok, info, _text, _code = self.client.whoami()
        if ok:
            self.backup.remember(household=(info or {}).get("household_name"))
            self.client.household_people()          # the on_people hook stores them

    def beat(self) -> bool:
        """One heartbeat. False only if the server could not be reached."""
        ok, msg, retryable = self.client.heartbeat()
        reachable = ok or not retryable             # "unknown token" is an answer too
        self.connection.report(reachable)
        if ok and time.monotonic() >= self._contacts_due:
            self._contacts_due = time.monotonic() + CONTACTS_EVERY_S
            try:
                self.refresh_contacts()
            except Exception:
                log.exception("could not copy the backup contacts")
        return ok

    def _backup(self, payload: dict) -> None:
        """The alert did not reach the server: tell the trusted people another way."""
        key = payload.get("client_event_id")
        door = str(payload.get("keyword", "")).startswith("door:")
        result = self.backup.alert(key, payload.get("category"), door)
        if result:
            self.follower.backup(key, result)

    # ---------------------------------------------------------- quiet mode
    @property
    def quiet(self) -> bool:
        choice = self._quiet_choice
        if choice is not None and time.monotonic() - choice[1] < FOLLOW_S:
            return choice[0]
        return self.cfg.quiet_alerts

    def alert_open(self) -> bool:
        return self.system.alert.is_active() or self.follower.snapshot() is not None

    def listening_muted(self) -> bool:
        return self.quiet and self.alert_open()

    def set_quiet(self, on: bool) -> None:
        """For the current alert only; the next one follows the setting again."""
        self._quiet_choice = (bool(on), time.monotonic())
        if on:
            self.live.stop("quiet")
            self.voice.stop()
        self.publish_quiet()

    def publish_quiet(self) -> None:
        if self.quiet:
            self.live.stop("quiet")
        msg = {"type": "quiet", "on": self.quiet}
        for sink in list(self.quiet_sinks):
            sink(msg)

    # ------------------------------------------------------- watch my home
    def _watch_say(self, line: str, silent: bool) -> None:
        """The door warning is spoken even when "quiet alerts" is set: someone coming
        home must hear it. Silent is the sleeping choice, or a silent alert in progress."""
        choice = self._quiet_choice
        if not silent and not (choice and choice[0] and self.quiet):
            self.voice.inner.speak(line)

    def arm_watch(self, mode: str, silent: bool = False) -> str | None:
        with self.lock:
            if self.practice.active:
                return "End practice first."
            if self.system.alert.is_active():
                return "Wait until the countdown is over."
            return self.watch.arm(mode, silent)

    def _door_alert(self, mode: str, silent: bool) -> None:
        """The entry delay ran out. Sent like any alert (retried, saved if offline)."""
        with self.lock:
            self.end_practice(announce=False)
            key = uuid.uuid4().hex
            log.warning("ALERT door opened while watched (%s)", mode)
            # A person's own alert that is still open stays the one on the screen.
            if self.follower.snapshot() is None:
                if silent:
                    self.set_quiet(True)
                self.follower.begin(key, "police", None, source="door")
            self._post({"keyword": f"door:{mode}", "clap_count": 0, "category": "police",
                        "modifier_phrase": None, "outcome": "activated", "client_event_id": key,
                        "dispatch_text": "Door opened while watched (household "
                                         f"{'asleep' if mode == 'sleeping' else 'away'}). A sensor, "
                                         "not a person: less certain than a HELP press."})

    # ------------------------------------------------------- practice mode
    def start_practice(self) -> bool:
        """Refused while a real alert is counting down or open."""
        with self.lock:
            if self.watch.on:                   # "nothing is sent" must stay true
                self.voice.speak(messages.PRACTICE_WHILE_WATCHING)
                return False
            if self.system.alert.is_active() or self.follower.snapshot() is not None:
                self.voice.speak(messages.PRACTICE_NOT_NOW)
                return False
            self.system.reset()                 # a half-finished voice attempt is dropped
            self.system.practice = True
            self.practice.start()
        log.info("practice mode on")
        return True

    def end_practice(self, announce: bool = True) -> None:
        with self.lock:
            if not self.practice.active:
                return
            self.system.discard_practice()
            self.system.practice = False
            if not self.system.alert.is_active():
                self.system.reset()
            self._unsilence()
            self.practice.end()
            if announce:
                self.voice.speak(messages.PRACTICE_ENDED)
        log.info("practice mode off")

    def real_help(self, service: str | None = None, silent: bool = False) -> None:
        """"This is real": leave practice and start a real countdown at once."""
        with self.lock:
            self.end_practice(announce=False)
            self.button(service, silent)

    def _unsilence(self) -> None:
        if self._practice_silent:
            self._practice_silent = False
            self._quiet_choice = None
            self.publish_quiet()

    def _on_practice_event(self, name: str, data: dict) -> None:
        """A rehearsed countdown: the follower and the backend are never involved."""
        if name == "countdown_start":
            self.practice.counting(data.get("service"))
            what = data.get("service") or data.get("category") or "general"
            self.voice.speak(messages.PRACTICE_REMINDER)
            self.voice.speak(messages.countdown(data.get("seconds"), what), interrupt=False)
        elif name == "cancelled":
            self.practice.cancelled()
        elif name == "alert":
            self._led(False)
            self.practice.sent()

    # ------------------------------------------------------ live listening
    def _accepted(self, event_id) -> bool:
        alert = self.follower.snapshot()
        return bool(alert and alert["status"] == "accepted" and alert["event_id"] == event_id)

    def stop_listening(self) -> None:
        """The household's "Stop listening to me"."""
        alert = self.follower.snapshot()
        self.live.stop_by_household(alert["event_id"] if alert else None)

    def false_alarm(self) -> bool:
        self.stop_listening()                  # before the server answers
        alert = self.follower.snapshot()
        # with a PIN, only someone who knows it may call a door alert off
        if alert and alert.get("source") == "door" and self.watch.on and self.watch.pin_set:
            return False
        return self.follower.false_alarm()

    def _on_alert_change(self, msg: dict) -> None:
        status = msg.get("status")
        if self.practice.active and status != "cancelled":
            # a real alert has news (saved from before): it comes first. On its own
            # thread, because the follower's lock is held here.
            threading.Thread(target=self.end_practice, daemon=True).start()
        if msg.get("source") == "door" and status in ("resolved", "false_alarm"):
            self.watch.alert_closed()
        if status != "accepted":               # closed, false alarm, or a new alert
            self.live.stop("closed")
        over = status in FINAL or (status == "cancelled" and self.follower.snapshot() is None)
        # never during a countdown: a silent one must stay silent if an older alert closes
        if over and self._quiet_choice is not None and not self.system.alert.is_active():
            self._quiet_choice = None
            self.publish_quiet()

    def _on_delivered(self, payload: dict, event_id) -> None:
        if payload.get("outcome") == "activated":
            door = str(payload.get("keyword", "")).startswith("door:")
            self.follower.delivered(payload.get("client_event_id"), event_id,
                                    source="door" if door else None)

    def _on_rejected(self, payload: dict) -> None:
        if payload.get("outcome") == "activated":
            self.follower.failed(payload.get("client_event_id"))

    # ------------------------------------------------------------- events
    def _on_event(self, name: str, data: dict) -> None:
        cfg = self.cfg
        if data.get("practice"):
            self._on_practice_event(name, data)
        elif name == "countdown_start":
            self.conversation.interrupt()
            self._led(True)
            what = data.get("service") or data.get("category") or "general"
            self.voice.speak(messages.countdown(data.get("seconds"), what))
        elif name == "countdown_tick":
            if data.get("remaining") in (5, 3, 2, 1):
                self.voice.speak(str(data["remaining"]))
        elif name == "alert":
            event = data["event"]
            text = format_dispatch(build_dispatch(event, channel=cfg.dispatch_channel))
            log.warning("ALERT %s", event.get("category"))
            key = uuid.uuid4().hex
            self.follower.begin(key, data.get("service"), data.get("named"))
            self._post({**self._payload(event), "outcome": "activated", "dispatch_text": text,
                        "client_event_id": key})
            self._led(False)
        elif name == "cancelled":
            log.info("Emergency cancelled")
            earlier = self.follower.cancelled()
            if earlier:
                log.info("an earlier alert is still %s", earlier["status"])
            self._post({**self._payload(data.get("event", {})), "outcome": "cancelled"})
            self._led(False)
        elif name == "keyword" and self.practice.active:
            self.voice.speak(messages.PRACTICE_REMINDER, interrupt=False)
        elif name == "retry":
            self.voice.speak(messages.retry_claps(data["count"], data["required"],
                                                  cfg.keyword if cfg.help_three_times else None)
                             if data["reason"] == "claps" else messages.RETRY_WORD)
        elif name == "attempt_failed":
            self.voice.speak(messages.ATTEMPT_FAILED)

    @staticmethod
    def _payload(event: dict) -> dict:
        return {"keyword": event.get("keyword", ""), "clap_count": event.get("clap_count", 0),
                "category": event.get("category"), "modifier_phrase": event.get("modifier_phrase")}

    def _post(self, payload: dict) -> None:
        # off-thread: never block the countdown/listener on the network
        def run():
            alert = payload.get("outcome") == "activated"
            key = payload.get("client_event_id")
            try:
                ok, msg, retryable = self.client.send(payload)
            except Exception as exc:          # e.g. the spool file cannot be written
                ok, msg, retryable = False, f"send failed ({type(exc).__name__})", False
            if alert and ok:
                self.follower.delivered(key, None)      # no-op if on_delivered already ran
            elif alert and (retryable or "saved offline" in msg):
                self.follower.queued(key)
            elif alert:
                self.follower.failed(key)
            (log.info if ok else log.error)("backend: %s", msg)
            if ok:
                self.connection.report(True)
            elif retryable:
                self.connection.report(False, certain=True)
            # kept for later = it did not get there. Refused for good = the server was reached.
            if alert and not ok and (retryable or "saved offline" in msg):
                try:
                    self._backup(payload)
                except Exception:
                    log.exception("backup text failed")
        t = threading.Thread(target=run, daemon=True)
        self._posts = [p for p in self._posts if p.is_alive()] + [t]
        t.start()

    def drain(self, timeout: float = 30.0) -> None:
        """Wait for in-flight POSTs (their retries end with a spool write) before exiting."""
        end = time.time() + timeout
        for t in list(self._posts):
            t.join(max(0.0, end - time.time()))

    def _led(self, on: bool) -> None:
        if self.led:
            self.led.on() if on else self.led.off()

    # ------------------------------------------------------------ controls
    def cancel(self) -> None:
        self.stop_listening()
        with self.lock:
            if self.system.cancel():
                log.info("CANCEL pressed")
            elif self.watch.state in ("arming", "entry") and not self.watch.pin_set:
                self.watch.disarm()                 # no PIN: the STOP button also turns it off

    def button(self, service: str | None = None, silent: bool = False) -> None:
        """HELP or a service button: start the cancellable countdown (ignored if one is running).

        `silent`: the device makes no sound for this alert, screen only (the same
        quiet mode as the Quiet button, chosen before the first sound)."""
        with self.lock:
            if silent:
                self.set_quiet(True)
                self._practice_silent = self.practice.active
            elif self.practice.active:
                self._unsilence()
            if self.system.inject_button(service):
                log.info("%s button pressed", service if service in SERVICES else "HELP")

    def _ticker(self) -> None:
        while not self.stop_event.wait(1.0):
            with self.lock:
                if self.system.alert.is_active():
                    self.system.tick_countdown()

    def _watcher(self) -> None:
        while not self.stop_event.wait(TICK_S):
            try:
                self.watch.tick()
            except Exception:
                log.exception("door watch failed")

    def _flush_now(self) -> None:
        try:                          # a bad spool/network must never kill the caller
            sent = self.client.flush_spool()
            if sent:
                log.info("re-sent %d spooled alert(s)", sent)
        except Exception:
            log.exception("spool flush failed - will retry")

    def _spool_flusher(self) -> None:
        while not self.stop_event.wait(self.flush_interval):
            self._flush_now()

    def _heartbeat(self) -> None:
        was_ok = None
        while not self.stop_event.is_set():
            self._beat_now.clear()
            try:
                ok = self.beat()
                if ok != was_ok:                  # log only on change, not every time
                    (log.info if ok else log.warning)("heartbeat: %s",
                                                      "ok" if ok else "no answer or refused")
                    was_ok = ok
            except Exception:
                log.exception("heartbeat failed - will retry")
            wait = self.heartbeat_interval
            if self.connection.fails:             # ask again soon, to be sure either way
                wait = min(wait, 5.0)
            end = time.monotonic() + wait
            while time.monotonic() < end and not self._beat_now.is_set():
                if self.stop_event.wait(0.5):
                    return

    def _power_watcher(self) -> None:
        while not self.stop_event.is_set():
            self.power.tick()
            if self.stop_event.wait(POWER_POLL_S):
                return

    def _setup_gpio(self, cancel_pin: int | None, led_pin: int | None,
                    help_pin: int | None = None, silent_pin: int | None = None) -> None:
        try:
            from gpiozero import LED, Button
        except Exception:
            log.warning("gpiozero not available - no GPIO cancel button")
            return
        if cancel_pin is not None:
            try:
                btn = Button(cancel_pin, pull_up=True, bounce_time=0.05)
                btn.when_pressed = self.cancel
                self._btn = btn
                log.info("CANCEL button on GPIO %d", cancel_pin)
            except Exception as exc:       # gpiozero present but no usable pin factory
                log.warning("GPIO unavailable (%s) - no GPIO cancel button, "
                            "press Enter in the terminal to cancel", exc)
                return
        if help_pin is not None:
            try:
                helper = Button(help_pin, pull_up=True, bounce_time=0.05)
                helper.when_pressed = self.button
                helper.hold_time = HELP_HOLD_S
                helper.when_held = self.help_held
                self._help_btn = helper
                log.info("HELP button on GPIO %d", help_pin)
            except Exception as exc:
                log.warning("GPIO HELP button unavailable (%s) - continuing without it", exc)
        if silent_pin is not None:
            try:
                quiet = Button(silent_pin, pull_up=True, bounce_time=0.05,
                               hold_time=SILENT_HOLD_S, hold_repeat=True)
                quiet.when_held = self.silent_held
                quiet.when_released = self.silent_released
                self._silent_btn = quiet
                log.info("SILENT HELP button on GPIO %d (hold %.1f s)", silent_pin, SILENT_HOLD_S)
            except Exception as exc:
                log.warning("GPIO silent button unavailable (%s) - continuing without it", exc)
        if led_pin is not None:
            try:
                self.led = LED(led_pin)
            except Exception as exc:
                log.warning("GPIO LED unavailable (%s) - continuing without it", exc)

    # ------------------------------------------------------ physical buttons
    def help_held(self) -> None:
        """The HELP button kept down. Outside practice the press already did its work."""
        with self.lock:
            if self.practice.active:
                self.real_help()

    def silent_held(self) -> None:
        """Called every SILENT_HOLD_S while the silent button stays down. A press
        shorter than that does nothing. In practice the first call rehearses and
        keeping it down is real."""
        with self.lock:
            self._silent_holds += 1
            if self._silent_holds == 1:
                self.button(silent=True)
            elif self._silent_holds == 2 and self.practice.active:
                self.real_help(silent=True)

    def silent_released(self) -> None:
        self._silent_holds = 0

    def flush_pending_alert(self) -> bool:
        """On shutdown: a countdown in progress is treated as a real alert (safety
        first - the person may be unable to cancel). It is sent, or spooled by the
        client if the network is down. Returns True if an alert was raised."""
        with self.lock:
            if self.system.practice_countdown:
                self.system.discard_practice()      # a rehearsal is never sent
                return False
            if not self.system.alert.is_active():
                return False
            log.warning("Shutting down during a countdown - sending the alert now")
            self.system.alert.cancel()          # stop the ticker from also firing it
            self.system._trigger_alert()        # emits 'alert' -> _post (send or spool)
            return True

    def _stdin_cancel(self) -> None:
        for _ in sys.stdin:           # Enter = cancel (works over SSH, handy for testing)
            self.cancel()

    # ----------------------------------------------------------------- run
    def run(self, cancel_pin=None, led_pin=None, use_gpio=True, simulate=False,
            help_pin=None, silent_pin=None) -> None:
        self.simulate = simulate
        if use_gpio:
            self._setup_gpio(cancel_pin, led_pin, help_pin, silent_pin)
        threading.Thread(target=self._ticker, daemon=True).start()
        threading.Thread(target=self._watcher, daemon=True).start()
        threading.Thread(target=self._spool_flusher, daemon=True).start()
        if not simulate or self.serve_ui:     # not for the one-shot scripted run
            threading.Thread(target=self._heartbeat, daemon=True).start()
        if self.power.fitted:
            threading.Thread(target=self._power_watcher, daemon=True).start()
        if sys.stdin and sys.stdin.isatty():
            threading.Thread(target=self._stdin_cancel, daemon=True).start()

        if simulate and self.serve_ui:
            # UI-driven simulation: stay up so the screen can run its own scripted flows.
            log.info("SIMULATE with UI bridge: no mic, waiting for UI commands")
            self.stop_event.wait()
            self.flush_pending_alert()
            self.drain()
            return
        if simulate:
            log.info("SIMULATE: running one scripted emergency (no mic)")
            with self.lock:
                self.system.inject_keyword(self.cfg.keyword)
                self.system.inject_claps(self.cfg.clap_pattern)
                self.system.inject_modifier("fire")
            while self.system.alert.is_active() and not self.stop_event.is_set():
                time.sleep(0.2)
            self.flush_pending_alert()
            self.drain()
            return

        with self.listener_lock:
            if self.listener is None:       # the screen may have started one already
                self.listener = Listener(self.cfg, self.system, self.voice,
                                         on_status=lambda m: log.info(m), lock=self.lock,
                                         conversation=self.conversation, muted=self.listening_muted,
                                         audio_tap=self.live, **self.listener_hooks)
                problem = self.listener.speech_problem()
                if problem:
                    log.error("VOICE TRIGGERS ARE OFF: %s. The HELP button still works.", problem)
                else:
                    log.info("speech recognition: %s", "ONLINE (audio is sent to Google)"
                             if self.cfg.speech_engine == "google" else "offline (vosk)")
                self.listener.start()
        log.info("MTEAS node up - keyword '%s', %d claps, backend %s",
                 self.cfg.keyword, self.cfg.clap_pattern, self.client.base_url)
        self.stop_event.wait()
        self.live.stop("shutdown")
        self.listener.stop()
        self.flush_pending_alert()
        self.drain()


def open_door(door_pin: int | None, check_pin: int | None, simulated: bool):
    """The door sensor: a reed switch on GPIO, the demo door, or None (not fitted)."""
    if door_pin is None:
        return SimDoor() if simulated else None
    try:
        from gpiozero import DigitalInputDevice
        contact = DigitalInputDevice(door_pin, pull_up=True)
        check = None if check_pin is None else DigitalInputDevice(check_pin, pull_up=True)
    except Exception as exc:
        log.error("door sensor unavailable (%s) - shown as not working", exc)
        return BrokenDoor()
    log.info("door sensor on GPIO %d%s", door_pin,
             "" if check_pin is None else f", check contact on GPIO {check_pin}")
    return GpioDoor(contact, check)


def open_power(mains_pin: int | None, low_pin: int | None, simulated: bool,
               mains_active: int = 1, low_active: int = 0):
    """A UPS board's signal pins, the demo source, or None (nothing to sense)."""
    if mains_pin is None:
        return SimPower() if simulated else None
    try:
        from gpiozero import DigitalInputDevice
        mains = DigitalInputDevice(mains_pin, pull_up=None, active_state=True)
        low = None if low_pin is None else DigitalInputDevice(low_pin, pull_up=None, active_state=True)
    except Exception as exc:
        log.error("power sensor unavailable (%s) - shown as unknown", exc)
        return BrokenPower()
    log.info("mains sense on GPIO %d%s", mains_pin,
             "" if low_pin is None else f", battery low on GPIO {low_pin}")
    return GpioPower(mains, low, mains_active, low_active)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="MTEAS wall node")
    ap.add_argument("--config", default=os.environ.get("MTEAS_CONFIG", "mteas_config.json"))
    ap.add_argument("--backend-url")
    ap.add_argument("--device-token")
    ap.add_argument("--cancel-pin", type=int, default=17, help="BCM GPIO for the CANCEL button (default 17)")
    ap.add_argument("--help-pin", type=int, help="BCM GPIO for a HELP button (off by default)")
    ap.add_argument("--silent-pin", type=int,
                    help="BCM GPIO for a silent HELP button, held 1.5 s (off by default; suggested 22)")
    ap.add_argument("--led-pin", type=int, help="BCM GPIO for an alert LED")
    ap.add_argument("--no-gpio", action="store_true")
    ap.add_argument("--door-pin", type=int,
                    help="BCM GPIO of the door reed switch, closed door = conducts (suggested 27)")
    ap.add_argument("--door-check-pin", type=int,
                    help="BCM GPIO of the second contact of a three-wire reed switch: shows a cut wire")
    ap.add_argument("--sim-door", action="store_true",
                    help="demo: a door that is opened from the screen (also with --simulate)")
    ap.add_argument("--watch-state", default="mteas_watch.json",
                    help="file that keeps the watch on over a restart")
    ap.add_argument("--mains-pin", type=int,
                    help="BCM GPIO of a UPS board's 'mains present' signal (see docs/POWER_AND_BACKUP.md)")
    ap.add_argument("--battery-low-pin", type=int, help="BCM GPIO of the UPS board's 'battery low' signal")
    ap.add_argument("--mains-active", type=int, choices=(0, 1), default=1,
                    help="pin level that means mains is present (default 1)")
    ap.add_argument("--battery-low-active", type=int, choices=(0, 1), default=0,
                    help="pin level that means the battery is low (default 0)")
    ap.add_argument("--sim-power", action="store_true",
                    help="demo: power cuts chosen on the screen (also with --simulate)")
    ap.add_argument("--sim-network", action="store_true",
                    help="demo: the screen may cut the internet (also with --simulate)")
    ap.add_argument("--contacts-file", default="mteas_contacts.json",
                    help="file that keeps the backup text numbers on the device")
    ap.add_argument("--entry-delay", type=int, help="override the door warning seconds")
    ap.add_argument("--exit-delay", type=int, help="override the seconds to go out when arming Away")
    ap.add_argument("--countdown", type=int, help="override countdown seconds")
    ap.add_argument("--no-voice", action="store_true", help="disable spoken prompts")
    ap.add_argument("--voice-language", help="play recordings from voices/<name>/ (else computer speech)")
    ap.add_argument("--simulate", action="store_true", help="no mic: run one scripted emergency silently and exit (with --ui-port: stay up for the UI and speak)")
    ap.add_argument("--spool", default="mteas_spool.jsonl", help="file for alerts that could not be sent")
    ap.add_argument("--log-file", default="emergency_events.log")
    ap.add_argument("--ui-port", type=int, default=0,
                    help="serve the local web-UI bridge on ws://127.0.0.1:PORT/ws (0 = off; suggested 8770)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    store = ConfigStore.load(args.config) if os.path.exists(args.config) else ConfigStore.default()
    cfg = store.current
    cfg.dispatch_channel = "backend"
    cfg.backend_url = args.backend_url or os.environ.get("MTEAS_BACKEND_URL") or cfg.backend_url
    cfg.device_token = args.device_token or os.environ.get("MTEAS_DEVICE_TOKEN") or cfg.device_token
    cfg.voice_language = (args.voice_language or os.environ.get("MTEAS_VOICE_LANGUAGE")
                          or cfg.voice_language)
    if args.countdown:
        cfg.countdown_seconds = args.countdown
    if args.entry_delay:
        cfg.watch_entry_seconds = args.entry_delay
    if args.exit_delay:
        cfg.watch_exit_seconds = args.exit_delay
    if not cfg.device_token:
        log.error("No device token. Create a household in the admin portal, then pass "
                  "--device-token or set MTEAS_DEVICE_TOKEN.")
        return 2

    client = BackendClient(cfg.backend_url, cfg.device_token, spool_path=args.spool)
    # a bare --simulate is a scripted, silent test run; with the UI it is a demo and speaks
    silent = args.no_voice or (args.simulate and not args.ui_port)
    voice = SilentVoice() if silent else Voice(lambda: cfg.voice_language)
    door = open_door(None if args.no_gpio else args.door_pin, args.door_check_pin,
                     args.sim_door or (args.simulate and args.door_pin is None))
    power = open_power(None if args.no_gpio else args.mains_pin, args.battery_low_pin,
                       args.sim_power or (args.simulate and args.mains_pin is None),
                       args.mains_active, args.battery_low_active)
    node = Node(store, client, voice, args.log_file, door=door, watch_path=args.watch_state,
                power=power, contacts_path=args.contacts_file)
    node.sim_network = args.sim_network or args.simulate
    node.simulate = args.simulate
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: node.stop_event.set())
    ui = None
    if args.ui_port:
        try:
            from pi.ui_server import UiBridge, UiServer
            ui = UiServer(UiBridge(node, config_path=args.config), port=args.ui_port)
            ui.start()
            node.serve_ui = True
        except Exception as exc:          # the UI is optional: never stop the safety node
            log.error("UI bridge not started: %s", exc)
            ui = None
    try:
        node.run(cancel_pin=args.cancel_pin, led_pin=args.led_pin, use_gpio=not args.no_gpio, simulate=args.simulate,
                 help_pin=args.help_pin, silent_pin=args.silent_pin)
    finally:
        if ui:
            ui.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
