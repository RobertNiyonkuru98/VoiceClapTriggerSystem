"""PyQt6 GUI for MTEAS (SRS 3.1 — a GUI for non-technical users / responders).

Product mental model (per user, 2026-07-20):
  The device is ALWAYS LISTENING. One click of "Start Listening" powers on the
  session; from then the full trigger runs hands-free from real sound:
      keyword -> clap sequence -> (optional) modifier -> countdown -> dispatch
  The GUI is the RESPONDER CONSOLE: it shows live state, the mic meter, the
  dispatch record, and (during countdown) the CANCEL button. The user does NOT
  click "hear keyword / hear claps" to demo the real flow — those live buttons
  are gone. A collapsed "Developer / Test" panel keeps the inject_* harness for
  deterministic demos without a mic (decision D1).

Live mic work runs in background threads (ListenerThread / CalibrateThread) so
the GUI never blocks and the mic meter updates in real time. There is NO
continuous conflict: only one capture runs at a time.
"""
from __future__ import annotations

import os
import sys
import time
from typing import Dict, List, Optional

from PyQt6.QtCore import pyqtSignal, QThread, QTimer, Qt, QByteArray
from PyQt6.QtGui import QIcon, QPixmap, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QTabWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QSpinBox, QSlider, QTextEdit, QListWidget,
    QMessageBox, QGroupBox, QComboBox, QProgressBar, QToolBar, QScrollArea,
    QCheckBox, QDoubleSpinBox,
)

from mteas.configuration import ConfigStore, Configuration
from mteas.emergency_system import EmergencySystem
from mteas.event_logger import EventLogger
from mteas.alert_manager import AlertManager
from mteas.dispatch import build_dispatch, format_dispatch
from mteas.clap_detector import block_energy
from mteas.listener import Listener, PyAudioStream
from mteas import dispatcher as dispatcher_mod
from mteas import messages
from mteas import recorded
from mteas.voice import Voice
from gui import theme




class EngineWorker(QThread):
    """Holds the EmergencySystem + logger. Inject API (sim/test) is called from
    the GUI thread; long mic capture is done by background threads."""
    stateChanged = pyqtSignal(str)
    systemEvent = pyqtSignal(str, object)
    logEntry = pyqtSignal(object)

    def __init__(self, config_store: ConfigStore, log_path: str):
        super().__init__()
        self.config_store = config_store
        self.logger = EventLogger(log_path)
        self.logger.on_log(lambda e: self.logEntry.emit(e))
        cfg = config_store.current
        from mteas.keyword_detector import KeywordDetector
        kd = KeywordDetector(cfg.keyword, cfg.speech_engine)
        self.system = EmergencySystem(config_store, self.logger,
                                      keyword_detector=kd)
        self.system.on(lambda n, d: (self.stateChanged.emit(self.system.state),
                                     self.systemEvent.emit(n, d)))
        self._wire_dispatch()

    def _wire_dispatch(self):
        cfg = self.config_store.current
        if cfg.dispatch_channel == "email" and cfg.responder_email:
            def _send(event_dict):
                from mteas.dispatch import build_dispatch, format_dispatch
                d = build_dispatch(event_dict)
                dispatcher_mod.send_email(cfg.responder_email, format_dispatch(d))
            self.system.dispatch_fn = _send
        else:
            self.system.dispatch_fn = None

    def inject_keyword(self, phrase=None):
        self.system.inject_keyword(phrase)

    def inject_claps(self, count: int):
        self.system.inject_claps(count)

    def inject_modifier(self, phrase=None):
        self.system.inject_modifier(phrase)

    def tick(self):
        if self.system.alert.is_active():
            self.system.tick_countdown()

    def cancel(self):
        self.system.cancel()

    def is_counting_down(self) -> bool:
        return self.system.alert.is_active()

    def calibrate_threshold(self, ambient: list) -> int:
        return self.system.clap.calibrate(ambient)

    def refresh_dispatch(self):
        self._wire_dispatch()


class CalibrateThread(QThread):
    status = pyqtSignal(str)
    done = pyqtSignal(int)
    error = pyqtSignal(str)

    def __init__(self, config: Configuration, system: EmergencySystem):
        super().__init__()
        self.config = config
        self.system = system

    def run(self):
        import time
        import pyaudio
        try:
            cfg = self.config
            p = pyaudio.PyAudio()
            st = p.open(format=pyaudio.paInt16, channels=1,
                        rate=cfg.mic_sample_rate, input=True,
                        frames_per_buffer=cfg.mic_block_size)
            ambient = []
            t0 = time.time()
            while time.time() - t0 < 1.0:
                ambient.append(block_energy(st.read(cfg.mic_block_size)))
            st.stop_stream(); st.close(); p.terminate()
            thr = self.system.clap.calibrate(ambient)
            self.done.emit(thr)
            self.status.emit(f"Threshold set to {thr}")
        except Exception as ex:
            self.error.emit(str(ex))


class ListenerThread(QThread):
    """ALWAYS-ON listener (the product's intended behaviour).

    Thin Qt adapter over mteas.listener.Listener -- the single implementation
    of keyword -> claps -> (optional) modifier shared with the headless Pi
    node. The Listener's blocking loop runs inside QThread.run(); its
    callbacks fire on this thread and are turned into Qt signals, which is how
    data reaches the GUI thread.

    stream_factory / recognizer / clock are injectable for tests; the defaults
    are PyAudio and mteas.speech (offline unless Google was chosen).
    """
    micLevel = pyqtSignal(float)
    status = pyqtSignal(str)
    clapProgress = pyqtSignal(str)   # live clap count during capture window
    error = pyqtSignal(str)
    speechUnavailable = pyqtSignal(str)   # why voice triggers are off

    def __init__(self, config: Configuration, system: EmergencySystem, voice: "Voice",
                 stream_factory=None, recognizer=None, clock=None):
        super().__init__()
        self.config = config
        self.system = system
        # Shared with DashboardTab (NOT a fresh Voice()) -- two independent
        # pyttsx3 engines speaking on overlapping timelines (step prompts here,
        # countdown/alert narration there) produced garbled/overlapping audio
        # during testing. One engine, one serialized queue, for the whole GUI.
        self.voice = voice
        kwargs = {}
        if recognizer is not None:
            kwargs["recognizer"] = recognizer
        if clock is not None:
            kwargs["clock"] = clock
        self._listener = Listener(
            config, system, voice,
            stream_factory=self._wrap_stream_factory(stream_factory or (lambda: PyAudioStream(config))),
            on_status=self.status.emit,
            on_mic_level=self.micLevel.emit,
            on_clap_progress=self.clapProgress.emit,
            **kwargs,
        )

    def _wrap_stream_factory(self, factory):
        # Old behaviour: if the mic cannot be opened, report it via `error`
        # and stop (rather than the headless node's endless retry, which
        # would pop a modal dialog every 5 seconds).
        def open_stream():
            try:
                return factory()
            except Exception as ex:
                self.error.emit(str(ex))
                self._listener._running = False
                raise
        return open_stream

    def stop_listening(self):
        self._listener._running = False

    def run(self):
        problem = self._listener.speech_problem()
        self._listener.run()          # reports the problem itself and returns
        if problem:
            self.speechUnavailable.emit(problem)


class DashboardTab(QWidget):
    # (ok, message) from the background POST thread -> shown on the dashboard
    backendResult = pyqtSignal(bool, str)

    def __init__(self, worker: EngineWorker):
        super().__init__()
        self.worker = worker
        self.listener: Optional[ListenerThread] = None
        lay = QVBoxLayout(self)

        # --- calm device screen: ring, state word, numeral, CANCEL ---
        self._state = "IDLE"
        self._claps_text = ""
        self._remaining: Optional[int] = None

        self.link_pill = theme.make_pill()
        self.spool_pill = theme.make_pill()
        self.spool_note = QLabel("")
        self.spool_note.setObjectName("muted")
        pills = QHBoxLayout()
        pills.addStretch(1); pills.addWidget(self.link_pill)
        pills.addWidget(self.spool_pill); pills.addStretch(1)
        lay.addLayout(pills)
        self.spool_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.spool_note)

        self.ring = theme.ListeningRing()
        ring_lay = QVBoxLayout(self.ring)
        self.countdown_lbl = QLabel("")
        self.countdown_lbl.setObjectName("numeral")
        self.countdown_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.countdown_lbl.setStyleSheet("background:transparent;")
        ring_lay.addWidget(self.countdown_lbl)
        lay.addWidget(self.ring, 1)

        self.state_lbl = QLabel("Ready")
        self.state_lbl.setObjectName("stateWord")
        self.state_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.state_lbl)

        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("muted")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setWordWrap(True)
        lay.addWidget(self.status_lbl)

        self.cancel_btn = QPushButton("CANCEL")
        self.cancel_btn.setObjectName("cancelBtn")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel)
        lay.addWidget(self.cancel_btn)

        # manual trigger: works with no microphone or speech model
        self.help_btn = QPushButton("HELP")
        self.help_btn.clicked.connect(lambda: self.worker.system.inject_button())
        lay.addWidget(self.help_btn)

        # quiet session control (not a big control) + mic meter
        self.start_btn = QPushButton("▶ Start Listening")
        self.start_btn.clicked.connect(self._toggle_listen)
        lay.addWidget(self.start_btn, 0, Qt.AlignmentFlag.AlignCenter)
        self.mic_bar = QProgressBar()
        self.mic_bar.setRange(0, 3000)
        self.mic_bar.setValue(0)
        self.mic_bar.setTextVisible(False)
        lay.addWidget(self.mic_bar)

        self.last_lbl = QLabel("Last event: —")
        lay.addWidget(self.last_lbl)

        self.last_lbl.setObjectName("mono")
        self.backend_lbl = QLabel("Backend: —")
        self.backend_lbl.setObjectName("mono")
        lay.addWidget(self.backend_lbl)
        self.backendResult.connect(self._on_backend_result)

        # Developer / Test harness (collapsed; not the product)
        dev = QGroupBox("Developer / Test (simulated, no mic)")
        dev.setCheckable(True); dev.setChecked(False)
        dv = QVBoxLayout(dev)
        self.kw_edit = QLineEdit(worker.config_store.current.keyword)
        b_kw = QPushButton("Inject keyword"); b_kw.clicked.connect(lambda: self.worker.inject_keyword(self.kw_edit.text() or None))
        self.clap_spin = QSpinBox(); self.clap_spin.setRange(0,10); self.clap_spin.setValue(2)
        b_clap = QPushButton("Inject claps"); b_clap.clicked.connect(lambda: self.worker.inject_claps(self.clap_spin.value()))
        self.mod_edit = QLineEdit("i need medical help")
        b_mod = QPushButton("Inject modifier"); b_mod.clicked.connect(lambda: self.worker.inject_modifier(self.mod_edit.text() or None))
        b_auto = QPushButton("Auto-run full flow"); b_auto.clicked.connect(self._auto)
        row = QHBoxLayout(); row.addWidget(QLabel("Keyword:")); row.addWidget(self.kw_edit); row.addWidget(b_kw)
        dv.addLayout(row)
        row2 = QHBoxLayout(); row2.addWidget(QLabel("Claps:")); row2.addWidget(self.clap_spin); row2.addWidget(b_clap)
        dv.addLayout(row2)
        row3 = QHBoxLayout(); row3.addWidget(QLabel("Modifier:")); row3.addWidget(self.mod_edit); row3.addWidget(b_mod)
        dv.addLayout(row3)
        dv.addWidget(b_auto)
        lay.addWidget(dev)

        # Dispatch (IoT-device / responder proxy)
        disp = QGroupBox("Dispatch (responder record)")
        dlay = QVBoxLayout(disp)
        self.dispatch_view = QTextEdit()
        self.dispatch_view.setReadOnly(True)
        self.dispatch_view.setPlainText("No dispatch yet.")
        dlay.addWidget(self.dispatch_view)
        lay.addWidget(disp)

        self.cd_timer = QTimer(); self.cd_timer.setInterval(1000)
        self.cd_timer.timeout.connect(self.worker.tick)
        self.cd_timer.timeout.connect(self._refresh)

        worker.stateChanged.connect(self._on_state)
        worker.systemEvent.connect(self._on_event)
        worker.logEntry.connect(lambda e: None)
        self.voice = Voice(lambda: worker.config_store.current.voice_language)   # GUI-thread narration
        self.listener_status = ""
        self._link_state = "connecting" if self._has_token() else "offline"
        self._spool_count = 0
        self._render()

    # ---- presentation helpers (no behaviour) ----
    def _has_token(self) -> bool:
        return bool(getattr(self.worker.config_store.current, "device_token", ""))

    def _is_listening(self) -> bool:
        return bool(self.listener and self.listener.isRunning())

    def set_spool_count(self, n: int):
        """Show the offline badge + note when saved messages are waiting."""
        self._spool_count = max(0, int(n))
        self._render()

    def _show_numeral(self, text: str):
        size = 96 if text.isdigit() else 28
        self.countdown_lbl.setStyleSheet(
            f"background:transparent;font-size:{size}px;color:{theme.state_colour(self._state)};")
        self.countdown_lbl.setText(text)

    def _render(self):
        st = self._state
        colour = theme.state_colour(st)
        self.state_lbl.setText(theme.state_word(
            st, self._is_listening(), self._claps_text, self._remaining))
        self.state_lbl.setStyleSheet(f"color:{colour};")
        self.ring.set_colour(colour, st != "IDLE")
        label = theme.LINK_STATES[self._link_state]
        cfg = self.worker.config_store.current
        who = getattr(cfg, "household_name", "") or self.worker.config_store.active
        theme.set_pill(self.link_pill, f"● {label[1]} · {who}", label[0])
        if self._spool_count:
            theme.set_pill(self.spool_pill, f"Offline · {self._spool_count} saved", theme.CLAY)
            self.spool_note.setText("Saved messages will be sent when the connection returns.")
        else:
            self.spool_pill.hide()
            self.spool_note.setText("")
        self.spool_pill.setVisible(bool(self._spool_count))

    # ---- session control ----
    def _toggle_listen(self):
        if self.listener and self.listener.isRunning():
            self.listener.stop_listening()
            self.start_btn.setText("▶ Start Listening")
            return
        self.listener = ListenerThread(self.worker.config_store.current, self.worker.system, self.voice)
        self.listener.micLevel.connect(lambda v: self.mic_bar.setValue(int(min(v, 3000))))
        self.listener.status.connect(self.status_lbl.setText)
        self.listener.clapProgress.connect(self._on_clap_progress)
        self.listener.error.connect(lambda e: QMessageBox.warning(self, "Listener error", e))
        self.listener.speechUnavailable.connect(self._on_speech_unavailable)
        self.listener.start()
        self.start_btn.setText("■ Stop Listening")
        self._render()

    def _on_speech_unavailable(self, problem: str):
        self.listener.wait()
        self.start_btn.setText("▶ Start Listening")
        self._render()
        self.status_lbl.setText(f"Voice triggers are OFF: {problem}")
        QMessageBox.warning(self, "Voice triggers off",
                            f"{problem}\n\nNo audio is sent anywhere. The HELP button still works.")

    def _on_clap_progress(self, text: str):
        self._claps_text = text
        self.status_lbl.setText(text)
        self._render()

    def _cancel(self):
        self.worker.cancel()

    def _auto(self):
        self.worker.inject_keyword(self.kw_edit.text() or None)
        self.worker.inject_claps(self.clap_spin.value())
        self.worker.inject_modifier(self.mod_edit.text() or None)

    def _on_state(self, state: str):
        self._state = state
        if state != "CLAP_VERIFY":
            self._claps_text = ""
        if state != "COUNTDOWN":
            self._remaining = None
        self._render()
        if state == "COUNTDOWN":
            self.cancel_btn.setEnabled(True)
            self.cd_timer.start()
        else:
            self.cd_timer.stop()
            self.cancel_btn.setEnabled(False)
            if state == "IDLE":
                self._show_numeral("")

    def _on_event(self, name: str, data):
        if name == "countdown_tick":
            remaining = data.get('remaining', 0)
            self._remaining = remaining
            self._show_numeral(str(remaining)); self._render()
            # Speak key countdown moments so the user can hear the timer
            if remaining in (5, 3, 2, 1):
                self.voice.speak(str(remaining))
        elif name == "countdown_start":
            seconds = data.get('seconds', 0)
            cat = data.get('category') or 'general'
            self._remaining = seconds
            self._show_numeral(str(seconds)); self._render()
            self.voice.speak(
                f"Emergency alert in {seconds} seconds. "
                f"Category: {cat}. Press cancel to abort."
            )
        elif name == "alert":
            event = data.get("event", {})
            cfg = self.worker.config_store.current
            d = build_dispatch(event, channel=cfg.dispatch_channel)
            dispatch_text = format_dispatch(d)
            # Nothing has been delivered or seen yet: never claim "sent" or help here.
            simulated = cfg.dispatch_channel == "simulated"
            self._show_numeral("Test" if simulated else "Sending")
            word = "SIMULATED" if simulated else "SENDING"
            shown = (dispatch_text.replace("DISPATCH SENT", f"DISPATCH {word}")
                     .replace("Status  : SENT", f"Status  : {word}"))
            self.dispatch_view.setPlainText(shown)
            self.last_lbl.setText(f"Last event: ALERT ({event.get('category')})")
            self.voice.speak(messages.TEST_MODE if simulated else messages.SENDING)
            # POST to backend if configured (non-blocking daemon thread)
            if cfg.dispatch_channel == "backend":
                self._post_to_backend(cfg.backend_url, {
                    "keyword":      event.get("keyword", ""),
                    "clap_count":   event.get("clap_count", 0),
                    "category":     event.get("category"),
                    "modifier_phrase": event.get("modifier_phrase"),
                    "outcome":      "activated",
                    "dispatch_text": dispatch_text,
                    "device_id":    cfg.device_token or "local",
                })
            QMessageBox.warning(self, "Emergency Alert", shown)
        elif name == "cancelled":
            self._show_numeral("Cancelled")
            self.dispatch_view.setPlainText("DISPATCH CANCELLED - no alert sent.")
            self.last_lbl.setText("Last event: CANCELLED")
            self.voice.speak("Emergency cancelled.")
            event = data.get("event", {})
            cfg = self.worker.config_store.current
            if cfg.dispatch_channel == "backend":
                self._post_to_backend(cfg.backend_url, {
                    "keyword":      event.get("keyword", ""),
                    "clap_count":   event.get("clap_count", 0),
                    "category":     event.get("category"),
                    "modifier_phrase": event.get("modifier_phrase"),
                    "outcome":      "cancelled",
                    "device_id":    cfg.device_token or "local",
                })
        elif name == "clap_fail":
            count = data.get('count', 0)
            required = data.get('required', 2)
            msg = f"Detected {count}/{required} claps — resetting"
            self.last_lbl.setText(f"Last event: {msg}")
            self.status_lbl.setText(f"⚠️ {msg}. Say the keyword and try again.")
            self.voice.speak(
                f"Detected {count} clap{'s' if count != 1 else ''}. "
                f"Need {required}. Please say the keyword and try again."
            )
        elif name == "reset":
            self.mic_bar.setValue(0)

    def _refresh(self):
        if self.worker.is_counting_down():
            self._remaining = self.worker.system.alert.remaining
            self._show_numeral(str(self._remaining)); self._render()
        else:
            self.cd_timer.stop()
            self.cancel_btn.setEnabled(False)

    def _post_to_backend(self, url: str, payload: dict):
        import threading
        def _send():
            try:
                cfg = self.worker.config_store.current
                token = getattr(cfg, "device_token", "")
                import requests
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                r = requests.post(f"{url.rstrip('/')}/api/dispatch", json=payload, headers=headers, timeout=35)
                if r.ok:
                    self.backendResult.emit(True, f"Backend: delivered (event #{r.json().get('id', '?')})")
                elif r.status_code == 401:
                    self.backendResult.emit(False, "Backend: REJECTED - unknown device token. Check Settings > device token.")
                else:
                    self.backendResult.emit(False, f"Backend: error {r.status_code}")
            except Exception as exc:
                self.backendResult.emit(False, f"Backend: unreachable ({type(exc).__name__})")
        threading.Thread(target=_send, daemon=True).start()

    def _on_backend_result(self, ok: bool, msg: str):
        self.backend_lbl.setText(msg)
        self.backend_lbl.setStyleSheet(f"color:{theme.ACTION if ok else theme.CLAY};")
        self._link_state = "linked" if ok else "offline"
        self._render()


class SettingsTab(QWidget):
    def __init__(self, worker: EngineWorker):
        super().__init__()
        self.worker = worker
        cs = worker.config_store
        cfg = cs.current

        # Wrap in a scroll area so nothing is clipped on small screens
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        inner = QWidget()
        scroll.setWidget(inner)
        lay = QVBoxLayout(inner)

        # ── How it works ───────────────────────────────────────────────
        flow_box = QGroupBox("⚡ How MTEAS works")
        fl = QVBoxLayout(flow_box)
        flow_lbl = QLabel(
            "① Say the <b>emergency keyword</b> (e.g. \"jesus\")<br>"
            "② <b>Clap</b> the required number of times within the window<br>"
            "③ (Optional) Speak a <b>modifier word</b> to name the emergency type<br>"
            "④ A countdown starts — press <b>CANCEL</b> to abort<br>"
            "⑤ If not cancelled, the alert is dispatched"
        )
        flow_lbl.setWordWrap(True)
        flow_lbl.setStyleSheet(f"color:{theme.MUTED};padding:4px;line-height:1.8;")
        fl.addWidget(flow_lbl)
        lay.addWidget(flow_box)

        # ── Core settings ──────────────────────────────────────────
        self.profile_combo = QComboBox()
        self.profile_combo.addItems(list(cs.profiles.keys()))
        self.profile_combo.setCurrentText(cs.active)
        self.profile_combo.currentTextChanged.connect(self._load_profile)
        lay.addWidget(QLabel("Active profile:")); lay.addWidget(self.profile_combo)

        self.kw = QLineEdit(cfg.keyword)
        self.kw.setToolTip("The word you say to start the emergency flow (e.g. 'jesus')")

        self.thr = QSlider(Qt.Orientation.Horizontal); self.thr.setRange(100, 3000)
        self.thr.setValue(cfg.threshold)
        self.thr.setToolTip(
            "Mic energy level a sound must reach to count as a clap.\n"
            "Use the Calibrate button to set this automatically from room noise."
        )

        self.pat = QSpinBox(); self.pat.setRange(1, 10); self.pat.setValue(cfg.clap_pattern)
        self.pat.setToolTip(
            "How many claps must be heard after the keyword.\n"
            "e.g. 2 means you must clap exactly twice."
        )

        self.cd = QSpinBox(); self.cd.setRange(1, 60); self.cd.setValue(cfg.countdown_seconds)
        self.cd.setToolTip("Seconds before the alert fires — press CANCEL during this window to abort")

        self.clap_win = QDoubleSpinBox(); self.clap_win.setRange(1.0, 15.0); self.clap_win.setSingleStep(0.5)
        self.clap_win.setValue(cfg.clap_window_seconds)
        self.clap_win.setToolTip("How many seconds you have to clap after the keyword is heard")

        self.mod_win = QDoubleSpinBox(); self.mod_win.setRange(1.0, 15.0); self.mod_win.setSingleStep(0.5)
        self.mod_win.setValue(cfg.modifier_window_seconds)
        self.mod_win.setToolTip(
            "How many seconds you have to speak the modifier word after clapping.\n"
            "Increase this if the modifier keeps failing to be recognised."
        )

        self.engine = QComboBox(); self.engine.addItems(["vosk", "google"])
        self.engine.setCurrentText(cfg.speech_engine)
        self.engine.setToolTip(
            "vosk   = offline: audio stays on this computer\n"
            "google = online: everything heard while listening is sent to Google"
        )

        self.voice_lang = QComboBox()
        self.voice_lang.addItem("Computer voice", "")
        for name in recorded.languages():
            self.voice_lang.addItem(f"Recordings: {name}", name)
        self._show_voice_language(cfg.voice_language)
        self.voice_lang.setToolTip(
            "Play recordings from voices/<name>/. A line without a recording\n"
            "is read by the computer."
        )

        self.channel = QComboBox(); self.channel.addItems(["simulated", "email", "backend"])
        self.channel.setCurrentText(cfg.dispatch_channel)
        self.responder = QLineEdit(cfg.responder_email)
        self.responder.setPlaceholderText("e.g. responder@example.com")
        self.backend_url = QLineEdit(getattr(cfg, "backend_url", "https://mteas-backend.onrender.com"))
        self.backend_url.setPlaceholderText("https://mteas-backend.onrender.com")
        
        self.device_token = QLineEdit(getattr(cfg, "device_token", ""))
        self.device_token.setPlaceholderText("Token generated by Admin Portal")

        for w, lbl in [
            (self.kw,          "Emergency keyword:"),
            (self.thr,         "Clap threshold (auto-set by Calibrate):"),
            (self.pat,         "Required claps:"),
            (self.clap_win,    "Clap capture window (seconds):"),
            (self.mod_win,     "Modifier capture window (seconds):"),
            (self.cd,          "Countdown seconds:"),
            (self.engine,      "Speech engine (vosk = offline, google = sends audio to Google):"),
            (self.voice_lang,  "Spoken lines:"),
            (self.channel,     "Dispatch channel:"),
            (self.responder,   "Responder email (for email dispatch):"),
            (self.backend_url, "Backend API URL (for backend dispatch):"),
            (self.device_token,"Device Token (links to Household):"),
        ]:
            lay.addWidget(QLabel(lbl)); lay.addWidget(w)

        self.b_cal = QPushButton("🎤  Calibrate clap threshold from room noise")
        self.b_cal.setToolTip(
            "Records 1 second of ambient noise and sets the clap threshold\n"
            "automatically. Run this before each session for best results."
        )
        self.b_cal.clicked.connect(self._calibrate)
        lay.addWidget(self.b_cal)

        self.auto_cal = QCheckBox("Auto-calibrate threshold every time Start Listening is pressed")
        self.auto_cal.setChecked(cfg.auto_calibrate_on_start)
        self.auto_cal.setToolTip(
            "On: the threshold is recalculated from 1s of room noise on every\n"
            "\"Start Listening\" click, silently overriding whatever is set above.\n"
            "Off: the threshold value shown above is used as-is, unchanged."
        )
        lay.addWidget(self.auto_cal)

        btn = QPushButton("💾  Save profile")
        btn.clicked.connect(self._save)
        lay.addWidget(btn)
        self.status = QLabel(""); lay.addWidget(self.status)

        # ── Editable emergency categories ────────────────────────────
        cat_box = QGroupBox("🏷  Emergency Categories (modifier words)")
        cat_lay = QVBoxLayout(cat_box)
        cat_help = QLabel(
            "After clapping, say a word from one of these categories to label "
            "the emergency type. Edit the comma-separated keywords and Save."
        )
        cat_help.setWordWrap(True)
        cat_help.setStyleSheet(f"color:{theme.MUTED};font-size:11px;padding-bottom:6px;")
        cat_lay.addWidget(cat_help)
        self._cat_edits: Dict[str, QLineEdit] = {}
        for cat, keywords in cfg.categories.items():
            row = QHBoxLayout()
            lbl = QLabel(f"{cat.capitalize()}:")
            lbl.setFixedWidth(72)
            lbl.setStyleSheet("font-weight:bold;")
            edit = QLineEdit(", ".join(keywords))
            edit.setToolTip(
                f"Comma-separated words that classify the emergency as '{cat}'.\n"
                "Example for fire: fire, smoke, burning, flame"
            )
            self._cat_edits[cat] = edit
            row.addWidget(lbl)
            row.addWidget(edit)
            cat_lay.addLayout(row)
        lay.addWidget(cat_box)

        # ── Clap-count -> category fallback ──────────────────────────
        clap_cat_box = QGroupBox("👏 Clap Count → Category (fallback when no modifier is heard)")
        ccc_lay = QVBoxLayout(clap_cat_box)
        ccc_help = QLabel(
            "If the modifier word isn't recognised (or none is spoken), the category "
            "is looked up here by how many times you clapped, instead of always "
            "falling back to 'general'. Leave a row as '(none)' to skip it."
        )
        ccc_help.setWordWrap(True)
        ccc_help.setStyleSheet(f"color:{theme.MUTED};font-size:11px;padding-bottom:6px;")
        ccc_lay.addWidget(ccc_help)
        self._clap_cat_combos: Dict[int, QComboBox] = {}
        clap_cat_options = ["(none)"] + sorted(cfg.categories.keys()) + ["general"]
        for count in range(1, 6):
            row = QHBoxLayout()
            lbl = QLabel(f"{count} clap{'s' if count != 1 else ''}:")
            lbl.setFixedWidth(72)
            combo = QComboBox(); combo.addItems(clap_cat_options)
            current = cfg.clap_category_map.get(str(count), "")
            combo.setCurrentText(current if current in clap_cat_options else "(none)")
            self._clap_cat_combos[count] = combo
            row.addWidget(lbl)
            row.addWidget(combo)
            ccc_lay.addLayout(row)
        lay.addWidget(clap_cat_box)

    def _show_voice_language(self, name: str):
        if self.voice_lang.findData(name) < 0:       # set by hand, e.g. a folder path
            self.voice_lang.addItem(f"Recordings: {name}", name)
        self.voice_lang.setCurrentIndex(self.voice_lang.findData(name))

    def _load_profile(self, name):
        self.worker.config_store.set_active(name)
        cfg = self.worker.config_store.current
        self.kw.setText(cfg.keyword); self.thr.setValue(cfg.threshold)
        self.pat.setValue(cfg.clap_pattern); self.cd.setValue(cfg.countdown_seconds)
        self.clap_win.setValue(cfg.clap_window_seconds)
        self.mod_win.setValue(cfg.modifier_window_seconds)
        self.auto_cal.setChecked(cfg.auto_calibrate_on_start)
        self.engine.setCurrentText(cfg.speech_engine)
        self._show_voice_language(cfg.voice_language)
        self.channel.setCurrentText(cfg.dispatch_channel)
        self.responder.setText(cfg.responder_email)
        self.backend_url.setText(getattr(cfg, "backend_url", "https://mteas-backend.onrender.com"))
        self.device_token.setText(getattr(cfg, "device_token", ""))
        for cat, edit in self._cat_edits.items():
            edit.setText(", ".join(cfg.categories.get(cat, [])))
        for count, combo in self._clap_cat_combos.items():
            current = cfg.clap_category_map.get(str(count), "")
            options = [combo.itemText(i) for i in range(combo.count())]
            combo.setCurrentText(current if current in options else "(none)")

    def _calibrate(self):
        self.b_cal.setEnabled(False)
        self.cal_thread = CalibrateThread(self.worker.config_store.current, self.worker.system)
        self.cal_thread.status.connect(self.status.setText)
        self.cal_thread.done.connect(lambda thr: (setattr(self.worker.config_store.current, "threshold", thr),
                                                  self.thr.setValue(thr),
                                                  self.status.setText(f"✅ Threshold set to {thr}")))
        self.cal_thread.error.connect(lambda e: QMessageBox.warning(self, "Calibrate error", e))
        self.cal_thread.finished.connect(lambda: self.b_cal.setEnabled(True))
        self.cal_thread.start()

    def _save(self):
        cfg = self.worker.config_store.current
        cfg.keyword = self.kw.text().strip() or cfg.keyword
        cfg.threshold = self.thr.value()
        cfg.clap_pattern = self.pat.value()
        cfg.clap_window_seconds = self.clap_win.value()
        cfg.modifier_window_seconds = self.mod_win.value()
        cfg.countdown_seconds = self.cd.value()
        cfg.auto_calibrate_on_start = self.auto_cal.isChecked()
        cfg.choose_engine(self.engine.currentText())
        cfg.voice_language = self.voice_lang.currentData()
        cfg.dispatch_channel = self.channel.currentText()
        cfg.responder_email = self.responder.text().strip()
        cfg.backend_url = self.backend_url.text().strip() or "https://mteas-backend.onrender.com"
        cfg.device_token = self.device_token.text().strip()
        # Also push the threshold live immediately -- otherwise it only takes
        # effect on the next app restart (the detector reads it once at
        # construction) or the next auto-calibration.
        self.worker.system.clap.threshold = cfg.threshold
        # Parse editable category QLineEdits back into lists
        for cat, edit in self._cat_edits.items():
            keywords = [kw.strip().lower() for kw in edit.text().split(",") if kw.strip()]
            if keywords:
                cfg.categories[cat] = keywords
        cfg.clap_category_map = {
            str(count): combo.currentText()
            for count, combo in self._clap_cat_combos.items()
            if combo.currentText() != "(none)"
        }
        store = self.worker.config_store
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "mteas_config.json")
        store.save(path)
        self.worker.refresh_dispatch()
        self.status.setText(f"✅ Saved profile '{store.active}'")


class LogTab(QWidget):
    def __init__(self, worker: EngineWorker):
        super().__init__()
        lay = QVBoxLayout(self)
        self.list = QListWidget()
        lay.addWidget(self.list)
        worker.logEntry.connect(self._append)

    def _append(self, entry: Dict):
        self.list.addItem(f"{entry.get('type'):<12} {entry}")


class MainWindow(QMainWindow):
    def __init__(self, worker: EngineWorker):
        super().__init__()
        self.setWindowTitle("MTEAS — Multi-Trigger Emergency Assistance System")
        self.resize(760, 680)
        self.worker = worker
        tabs = QTabWidget()
        tabs.addTab(DashboardTab(worker), "Dashboard")
        tabs.addTab(SettingsTab(worker), "Settings")
        tabs.addTab(LogTab(worker), "Event Log")
        self.setCentralWidget(tabs)

    def closeEvent(self, event):
        self.worker.cancel()
        event.accept()


_ICON_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#E53935"/>
      <stop offset="100%" stop-color="#9B1B1B"/>
    </linearGradient>
  </defs>
  <path d="M16 2 L28 6.5 L28 17.5 C28 24 22.5 29 16 31 C9.5 29 4 24 4 17.5 L4 6.5 Z" fill="url(#bg)"/>
  <rect x="8.5"  y="14.5" width="3" height="5.5" rx="1.5" fill="white" opacity="0.75"/>
  <rect x="13"   y="11"   width="3" height="12"   rx="1.5" fill="white"/>
  <rect x="17.5" y="13"   width="3" height="8.5"  rx="1.5" fill="white" opacity="0.85"/>
  <rect x="22"   y="15.5" width="3" height="4"    rx="1.5" fill="white" opacity="0.60"/>
</svg>"""


def _build_icon() -> QIcon:
    renderer = QSvgRenderer(QByteArray(_ICON_SVG))
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(_build_icon())
    app.setStyleSheet(theme.APP_STYLESHEET)
    base = os.path.dirname(os.path.dirname(__file__))
    cfg_path = os.path.join(base, "mteas_config.json")
    if os.path.exists(cfg_path):
        try:
            store = ConfigStore.load(cfg_path)
        except Exception:
            store = ConfigStore.default()
    else:
        # First run: seed with the original project's settings so the keyword
        # the user trained on ("jesus") carries over (config.py WAKE_WORD).
        store = ConfigStore.default()
        store.current.keyword = "jesus"
        store.current.threshold = 500
        store.save(cfg_path)
    log_path = os.path.join(base, "emergency_events.log")
    worker = EngineWorker(store, log_path)
    win = MainWindow(worker)
    win.show()
    rc = app.exec()
    sys.exit(rc)


if __name__ == "__main__":
    main()
