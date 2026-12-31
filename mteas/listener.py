"""Qt-free always-on listener (keyword -> claps -> optional modifier).

This is the single keyword->claps->modifier implementation: the headless
Raspberry Pi node uses it directly and gui/app.py's `ListenerThread` is a thin
Qt adapter over it. It only *feeds* the EmergencySystem (inject_*); it does not
run the countdown - the caller ticks `system.tick_countdown()` once a second.

Everything that touches hardware or the network is injectable so the whole
state machine can be tested with a fake microphone:
    stream_factory() -> object with read(n, exception_on_overflow=False) -> bytes
                        and close()
    recognizer(frames, sample_rate) -> lower-case phrase or ""
        The default is mteas.speech.SpeechRecogniser (offline unless opted out);
        if it reports a problem() the microphone is not used at all.
    clock() -> seconds (a fake clock lets tests run instantly)
"""
from __future__ import annotations

import threading
import time
from contextlib import nullcontext
from typing import Callable, List, Optional

from .clap_detector import block_energy, detect_claps
from . import messages
from .configuration import Configuration
from .emergency_system import (EmergencySystem, STATE_CLAP, STATE_IDLE,
                               STATE_MODIFIER, own_words)
from .speech import SpeechRecogniser


# "HELP three times" (Configuration.help_three_times): this many, this close together.
# 15 s spans the first HELP, the spoken reply and the clap window.
REPEAT_COUNT = 3
REPEAT_WINDOW_S = 15.0
_REPEATED = -1          # what _capture_claps returns when the keyword came three times


def keyword_recognized(phrase: Optional[str], keyword: str) -> bool:
    return bool(phrase) and keyword in (phrase or "")


class PyAudioStream:
    """Thin wrapper so the Listener only needs read()/close()."""

    def __init__(self, cfg: Configuration, device_index: Optional[int] = None):
        import pyaudio
        self._pa = pyaudio.PyAudio()
        self._stream = self._pa.open(
            format=pyaudio.paInt16, channels=1, rate=cfg.mic_sample_rate,
            input=True, frames_per_buffer=cfg.mic_block_size,
            input_device_index=device_index)

    # Overflow is not an error: recognising takes a moment and audio that piles up
    # meanwhile may be dropped.
    def read(self, n: int, exception_on_overflow: bool = False) -> bytes:
        return self._stream.read(n, exception_on_overflow=exception_on_overflow)

    def close(self) -> None:
        try:
            self._stream.stop_stream()
            self._stream.close()
        finally:
            self._pa.terminate()


class _Tapped:
    """The one microphone stream, with a copy of each block for live listening."""

    def __init__(self, stream, feed):
        self.stream, self.feed = stream, feed

    def read(self, n: int, *args, **kwargs) -> bytes:
        data = self.stream.read(n, *args, **kwargs)
        try:
            self.feed(data)
        except Exception:          # it must never disturb the triggers
            pass
        return data

    def close(self) -> None:
        self.stream.close()


class Listener:
    def __init__(
        self,
        config: Configuration,
        system: EmergencySystem,
        voice,
        *,
        stream_factory: Optional[Callable[[], object]] = None,
        recognizer: Optional[Callable[..., str]] = None,
        on_status: Callable[[str], None] = lambda msg: None,
        on_mic_level: Callable[[float], None] = lambda e: None,
        on_clap_progress: Optional[Callable[[str], None]] = None,
        clock: Callable[[], float] = time.time,
        lock: Optional[threading.RLock] = None,
        on_heard: Optional[Callable[[str, str, bool], None]] = None,
        on_window: Optional[Callable[[str, Optional[float]], None]] = None,
        conversation=None,
        muted: Callable[[], bool] = lambda: False,
        audio_tap=None,
    ):
        self.config = config
        self.system = system
        self.voice = voice
        self.stream_factory = stream_factory or (lambda: PyAudioStream(config, config.mic_device_index))
        self.recognizer = recognizer or SpeechRecogniser(config)
        self.on_status = on_status
        self.on_mic_level = on_mic_level
        # Optional separate channel for live clap progress (the GUI shows it
        # with a time-left suffix). None -> falls back to on_status.
        self.on_clap_progress = on_clap_progress
        self.clock = clock
        # Observation-only hooks (UI feedback); they never influence the flow.
        #   on_heard(stage, text, matched): every non-empty recognised phrase
        #   on_window(name, seconds_left): "keyword"|"claps"|"modifier"|"idle"
        self.on_heard = on_heard
        self.on_window = on_window
        self.conversation = conversation      # questions after an alert (optional)
        self.muted = muted                    # quiet mode: do not listen at all
        # live listening (mteas.live_listen): feed(block) and tapping()
        self.audio_tap = audio_tap
        self.has_stream = False
        self._carry: List[bytes] = []
        self._said: List[tuple] = []             # (time, in practice) of each recent keyword
        self._answer_key = None                  # which asking of which question we are on
        self._answer_tail: List[bytes] = []      # end of the last answer recording
        self._lock = lock or nullcontext()
        self._running = False
        self._thread: Optional[threading.Thread] = None

    # ------------------------------------------------------------------ run
    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self.run, name="mteas-listener", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=10)

    def run(self) -> None:
        """Blocking loop. Re-opens the mic if it disappears (NFR5.3)."""
        self._running = True
        for warning in self._speech("warnings") or []:
            self.system.logger.log_error(warning)
            self.on_status(f"Warning: {warning}")
        while self._running:
            problem = self.speech_problem()
            if problem:
                self._speech_off(problem)
                return
            stream = None
            try:
                stream = self.stream_factory()
                if self.audio_tap is not None:
                    stream = _Tapped(stream, self.audio_tap.feed)
                self.calibrate(stream)
                self.has_stream = True
                while self._running and not self.speech_problem():
                    self.run_cycle(stream)
            except Exception as exc:
                self.system.logger.log_error(f"listener: {exc}")
                self.on_status(f"Listener error: {exc} - retrying in 5s")
                with self._lock:
                    self.system.reset()
                self._sleep(5.0)
            finally:
                self.has_stream = False
                self._carry = []
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
        self.on_status("Stopped listening.")

    # --------------------------------------------------------------- speech
    def _speech(self, name: str):
        fn = getattr(self.recognizer, name, None)
        return fn() if fn else None

    def speech_problem(self) -> Optional[str]:
        return self._speech("problem")

    def _speech_off(self, problem: str) -> None:
        """No speech recognition: say so and stop. No other engine is tried."""
        self._running = False
        self.system.logger.log_error(f"voice triggers off: {problem}")
        self.on_status(f"Voice triggers are OFF: {problem}. The HELP button still works.")
        with self._lock:
            busy = self.system.alert.is_active()
            if not busy:
                self.system.reset()
        if not busy and not self.muted():
            self.voice.speak(messages.VOICE_OFF)

    def _recognise(self, frames: List[bytes], words) -> str:
        """`words`: the only words expected in this window (offline grammar), None = any."""
        rate = self.config.mic_sample_rate
        if getattr(self.recognizer, "takes_words", False):
            return self.recognizer(frames, rate, words=words)
        return self.recognizer(frames, rate)

    def _while_blocked(self, stream, cfg, fn, keep: bool = False):
        """Run a slow call (speech recognition, waiting for our own voice). While
        live listening is on, keep reading the microphone so the responder still
        hears; `keep` saves those blocks for the next keyword window."""
        if self.audio_tap is None or not self.audio_tap.tapping():
            return fn()
        result: list = []
        def run():
            try:
                result.append((True, fn()))
            except BaseException as exc:
                result.append((False, exc))
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        generation = getattr(self.voice, "generation", 0)
        frames: List[bytes] = []
        limit = int(cfg.modifier_window_seconds * cfg.mic_sample_rate / cfg.mic_block_size) + 1
        while worker.is_alive():
            frames.append(stream.read(cfg.mic_block_size, exception_on_overflow=False))
            del frames[:-limit]
        ok, value = result[0]
        if not ok:
            raise value
        if keep and getattr(self.voice, "generation", 0) == generation:
            self._carry = frames
        return value

    def _sleep(self, seconds: float) -> None:
        end = time.time() + seconds
        while self._running and time.time() < end:
            time.sleep(0.1)

    # ------------------------------------------------------------ calibrate
    def calibrate(self, stream) -> None:
        cfg = self.config
        if cfg.auto_calibrate_on_start:
            ambient = []
            t0 = self.clock()
            while self.clock() - t0 < 1.0:
                ambient.append(block_energy(stream.read(cfg.mic_block_size)))
            thr = self.system.clap.calibrate(ambient)
            cfg.threshold = thr
            self.on_status(f"Calibrated threshold: {thr} - listening (say the keyword)")
        else:
            self.system.clap.threshold = cfg.threshold
            self.on_status(f"Using saved threshold: {cfg.threshold} - listening (say the keyword)")

    # ---------------------------------------------------------------- hooks
    def _heard(self, stage: str, text: str, matched: bool) -> None:
        if self.on_heard and text:
            try:
                self.on_heard(stage, text, matched)
            except Exception:
                pass

    def _window(self, name: str, left: Optional[float]) -> None:
        if self.on_window:
            try:
                self.on_window(name, left)
            except Exception:
                pass

    # ---------------------------------------------------------------- cycle
    def run_cycle(self, stream) -> None:
        """One pass: keyword window -> (claps -> modifier). Returns when done."""
        cfg = self.config
        bd = cfg.mic_block_size / cfg.mic_sample_rate

        # While a countdown runs the listener must not feed the engine: a stale
        # keyword/clap/modifier would restart or extend it. Just keep draining
        # the mic (one block, which also paces the loop) and come back.
        with self._lock:
            counting_down = self.system.alert.is_active()
        if counting_down:
            self._said = []
            self._window("idle", None)
            self._flush(stream, cfg, 1)
            return

        # Quiet mode: read and discard, nothing is recorded or recognised.
        if self.muted():
            self._said = []
            self._window("idle", None)
            self._flush(stream, cfg, 1)
            return

        # Never listen for the keyword over the device's own voice (alert status
        # lines contain "help"): wait it out, and drop a window it spoke into.
        if getattr(self.voice, "busy", False):
            self._carry = []
            self._while_blocked(stream, cfg, self.voice.wait)
            self._flush(stream, cfg, 3)
        spoken = getattr(self.voice, "generation", 0)

        if self._answer_token() is not None:
            self._capture_answer(stream, cfg, bd, spoken)
            return

        frames, self._carry = self._carry, []
        start = self.clock()
        while self.clock() - start < cfg.modifier_window_seconds and self._running:
            data = stream.read(cfg.mic_block_size)
            self.on_mic_level(block_energy(data))
            frames.append(data)
            self._window("keyword", max(0.0, cfg.modifier_window_seconds - (self.clock() - start)))
            # stop early so an answer spoken right after a question is not lost
            if getattr(self.voice, "generation", 0) != spoken or self._answer_token() is not None:
                return
        if getattr(self.voice, "generation", 0) != spoken or self.muted():
            return
        self._window("keyword", 0.0)      # recognising (the recogniser may block on the network)
        # Open vocabulary on purpose: offered only the keyword and "[unk]", Vosk
        # hears it in other words ("health" and "held" become "help").
        phrase = self._while_blocked(stream, cfg, lambda: self._recognise(frames, None), keep=True)
        matched = keyword_recognized(phrase, cfg.keyword)
        self._heard("keyword", phrase, matched)
        if not matched:
            return
        self._carry = []
        if self._said_enough(phrase):
            self._repeated(stream, cfg, STATE_IDLE, phrase)
            return

        self.on_status(f"Heard '{phrase}' - clap now")
        self.voice.speak(messages.keyword_heard(cfg.clap_pattern, self._keep_saying()))
        if not self._inject(STATE_IDLE, self.system.inject_keyword, phrase):
            return
        self._while_blocked(stream, cfg, self.voice.wait)

        # The claps, then the word. The engine allows one more go without the
        # keyword (guided retry); buttons are not held up, they act on the engine.
        while self._attempt(stream, cfg, bd):
            if not self._running:
                with self._lock:
                    self.system.reset()
                return
            self._while_blocked(stream, cfg, self.voice.wait)   # "clap again"

    def _keep_saying(self) -> Optional[str]:
        return self.config.keyword if self.config.help_three_times is True else None

    def _said_enough(self, phrase: Optional[str]) -> bool:
        """Count the keywords in one recording, mis-hearings and all, by the same rule
        as a single one. True at three within REPEAT_WINDOW_S, if turned on."""
        if self.config.help_three_times is not True:
            self._said = []
            return False
        now, practice = self.clock(), self.system.practice
        self._said += [(now, practice)] * (phrase or "").count(self.config.keyword)
        self._said = [(t, p) for t, p in self._said
                      if now - t <= REPEAT_WINDOW_S and p == practice]
        return len(self._said) >= REPEAT_COUNT

    def _repeated(self, stream, cfg, expected_state: str, phrase: str) -> None:
        """No claps wanted: ask for the service once (silence = all of them)."""
        self._said = []
        if not self._inject(expected_state, self.system.inject_repeat, phrase):
            return
        self.on_status(f"Heard '{cfg.keyword}' three times - say a service or stay silent")
        self.voice.speak(messages.repeat_heard(cfg.keyword))
        self._while_blocked(stream, cfg, self.voice.wait)
        self._capture_modifier(stream, cfg, repeat=True)

    def _retrying(self) -> bool:
        with self._lock:
            return self.system.state == STATE_CLAP and not self.system.alert.is_active()

    def _attempt(self, stream, cfg, bd) -> bool:
        """One clap window and, after it, the word. True = the engine asks again."""
        count = self._capture_claps(stream, cfg, bd)
        if count is None:        # engine was cancelled/reset/restarted meanwhile
            return False
        if count == _REPEATED:
            return False
        if count < cfg.clap_pattern:
            retry = self._retrying()
            self.on_status(f"Only {count}/{cfg.clap_pattern} claps detected - "
                           + ("clap again." if retry else "say the keyword and try again."))
            return retry
        self._said = []
        self.voice.speak(messages.claps_heard(count))
        self.on_status(f"Claps: {count} - modifier next (optional)")

        with self._lock:
            in_modifier = self.system.state == STATE_MODIFIER
        if in_modifier:
            self._while_blocked(stream, cfg, self.voice.wait)
            self.voice.speak(messages.SAY_MODIFIER)
            self._while_blocked(stream, cfg, self.voice.wait)  # else the recognizer hears our own TTS prompt
            self._capture_modifier(stream, cfg)
            return self._retrying()
        return False

    def _answer_token(self):
        return self.conversation.listening_token() if self.conversation else None

    def _capture_answer(self, stream, cfg, bd, spoken: int) -> None:
        """Listen for a fixed answer word. Never feeds the engine."""
        self._window("idle", None)
        token = self._answer_token()
        key = (token, spoken)
        if key != self._answer_key:
            self._answer_key, self._answer_tail = key, []
            self._flush(stream, cfg, int(0.3 / bd) + 1)     # tail of our own voice
        started = getattr(self.conversation, "capture_started", None)
        capture = started() if started else None
        try:
            # the last second again: an answer may straddle two recordings
            frames: List[bytes] = list(self._answer_tail)
            start = self.clock()
            while (self.clock() - start < cfg.modifier_window_seconds and self._running
                   and self._answer_token() == token):
                data = stream.read(cfg.mic_block_size)
                self.on_mic_level(block_energy(data))
                frames.append(data)
            self._answer_tail = frames[-int(1.0 / bd):]
            if (getattr(self.voice, "generation", 0) != spoken or self.muted()
                    or self._answer_token() != token):
                return
            answers = messages.ANSWER_WORDS.get(token[1], {}).values() if token else []
            words = [w for ws in answers for w in ws]
            phrase = self._while_blocked(stream, cfg, lambda: self._recognise(frames, words))
            if phrase:
                self.conversation.heard(token, phrase)
        finally:
            if capture is not None:
                self.conversation.capture_done(capture)

    def _inject(self, expected_state: str, fn, *args) -> bool:
        """Call an inject_* method only if the engine is still in `expected_state`
        and no countdown is running (checked atomically under the lock). A cancel,
        reset or alert that happened while we were capturing makes this a no-op."""
        with self._lock:
            if self.system.state != expected_state or self.system.alert.is_active():
                self.on_status("Engine state changed while listening - discarding this attempt.")
                return False
            fn(*args)
            return True

    def _flush(self, stream, cfg, blocks: int) -> None:
        for _ in range(blocks):
            try:
                stream.read(cfg.mic_block_size, exception_on_overflow=False)
            except Exception:
                break

    def _capture_claps(self, stream, cfg, bd) -> Optional[int]:
        self._flush(stream, cfg, 3)  # clear the TTS echo edge
        energies: List[float] = []
        frames: List[bytes] = []                 # kept only to count the keyword
        repeat = cfg.help_three_times is True
        spoken = getattr(self.voice, "generation", 0)
        last = -1
        start = self.clock()
        while self.clock() - start < cfg.clap_window_seconds and self._running:
            data = stream.read(cfg.mic_block_size)
            if repeat:
                frames.append(data)
            e = block_energy(data)
            energies.append(e)
            self.on_mic_level(e)
            self._window("claps", max(0.0, cfg.clap_window_seconds - (self.clock() - start)))
            current, _ = detect_claps(energies, bd, self.system.clap.threshold)
            if current != last:
                last = current
                msg = f"{current} clap(s) detected - need {cfg.clap_pattern}"
                if self.on_clap_progress:
                    left = max(0.0, cfg.clap_window_seconds - (self.clock() - start))
                    self.on_clap_progress(f"{msg} - {left:.0f}s left")
                else:
                    self.on_status(msg)
        self._window("idle", None)
        count, _ = self.system.clap.analyze(energies, bd)
        # someone who can not clap says the keyword instead; never count our own voice
        if repeat and getattr(self.voice, "generation", 0) == spoken:
            phrase = self._while_blocked(stream, cfg, lambda: self._recognise(frames, None))
            self._heard("keyword", phrase, keyword_recognized(phrase, cfg.keyword))
            if self._said_enough(phrase):
                self._repeated(stream, cfg, STATE_CLAP, phrase)
                return _REPEATED
        if not self._inject(STATE_CLAP, self.system.inject_claps, count):
            return None
        return count

    def _capture_modifier(self, stream, cfg, repeat: bool = False) -> None:
        self._flush(stream, cfg, 4)
        frames: List[bytes] = []
        start = self.clock()
        while self.clock() - start < cfg.modifier_window_seconds and self._running:
            data = stream.read(cfg.mic_block_size)
            self.on_mic_level(block_energy(data))
            frames.append(data)
            self._window("modifier", max(0.0, cfg.modifier_window_seconds - (self.clock() - start)))
        self._window("modifier", 0.0)     # recognising
        # open vocabulary too: a grammar picked the wrong service from noisy speech
        mod = self._while_blocked(stream, cfg, lambda: self._recognise(frames, None)) or None
        # after three keywords, "help" again names no service
        named = self.system.modifier.classify(own_words(mod) if repeat else mod) is not None
        if mod:
            self._heard("modifier", mod, named)
        self._window("idle", None)
        if mod:
            self.on_status(f"Modifier heard: '{mod}'")
            if named:
                self.voice.speak(messages.modifier_received(mod))
        else:
            self.on_status("No modifier heard - proceeding to countdown")
        # Always advance the state machine, or it stays stuck in MODIFIER.
        self._inject(STATE_MODIFIER, self.system.inject_modifier, mod)
