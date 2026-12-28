"""Non-blocking text-to-speech used by the GUI and the headless Pi node (Qt-free)."""
from __future__ import annotations

import sys
import time

import logging
from typing import Callable

from . import recorded

log = logging.getLogger("mteas.voice")


class Voice:
    """Non-blocking TTS feedback (decision D9). A daemon worker thread
    serializes all speech through one pyttsx3 engine so the GUI thread and
    the ListenerThread are never stalled. Call wait() in a background thread
    when the next step must not start until the prompt has finished.

    `language` returns the folder of recorded lines to use ("" = none). A line
    with a recording is played; any other is read out by the computer."""

    def __init__(self, language: Callable[[], str] = lambda: ""):
        import queue as _queue
        import threading as _threading
        self._engine = None
        self._language = language
        self._q = _queue.Queue()
        self.generation = 0      # bumps on every utterance (the listener checks it)
        self._seq = self._playing = self._cut = 0
        ready = _threading.Event()
        _threading.Thread(target=self._start, args=(ready,), daemon=True).start()
        ready.wait(10.0)

    def _start(self, ready) -> None:
        """Create the engine on the speech thread itself (Windows speech objects
        must be used by the thread that made them), then serve the queue."""
        try:
            if sys.platform == "win32":
                e = _SapiEngine()
            else:
                import pyttsx3
                e = pyttsx3.init()
                e.setProperty("volume", 1.0)
                e.setProperty("rate", 150)
            try:                        # lets stop() cut a sentence from the speech thread itself
                e.connect("started-word", self._on_word)
            except Exception:
                pass
            self._engine = e
        except Exception as exc:
            log.warning("Speech is off: text-to-speech could not start (%s: %s)",
                        type(exc).__name__, exc)
        ready.set()
        self._worker()                  # recordings play even without text-to-speech

    def _on_word(self, *_args, **_kw) -> None:
        if self._playing <= self._cut:
            self._engine.stop()

    def _worker(self) -> None:
        while True:
            item = self._q.get()
            if item is None:
                self._q.task_done()
                return
            self._playing, text, path = item
            try:
                if path is not None and self._playing > self._cut:
                    if recorded.play(path, lambda: self._playing <= self._cut):
                        text = None         # played (or stopped)
                if text is not None and self._engine is not None and self._playing > self._cut:
                    self._engine.say(text)
                    self._engine.runAndWait()
            except Exception:
                pass
            self._q.task_done()

    def speak(self, text: str, interrupt: bool = True) -> None:
        """Queue a line (its recording if there is one, else TTS). If interrupt=True, flush any stale pending
        utterances so the latest message plays as soon as possible."""
        path = recorded.find(self._language(), text)
        if self._engine is None and path is None:
            return
        if interrupt:
            self._flush()
        self.generation += 1
        self._seq += 1
        self._q.put((self._seq, text, path))

    def _flush(self) -> None:
        while not self._q.empty():
            try:
                self._q.get_nowait()
                self._q.task_done()
            except Exception:
                break

    def stop(self) -> None:
        """Drop queued speech and cut the current sentence (computer speech: at the next word)."""
        self._cut = self._seq
        self._flush()

    @property
    def busy(self) -> bool:
        """True while something is queued or being spoken."""
        return self._q.unfinished_tasks > 0

    def wait(self, timeout: float = 15.0) -> None:
        """Block the calling thread until all queued speech has played, but never
        longer than `timeout`: a stuck speech engine must not stop the listener.
        Safe to call from a background thread (e.g. ListenerThread)."""
        end = time.monotonic() + timeout
        while self.busy and time.monotonic() < end:
            time.sleep(0.05)


class _SapiEngine:
    """The bits of the pyttsx3 engine used here, straight on Windows SAPI.
    pyttsx3 2.99 hangs or falls silent when driven from a worker thread."""

    def __init__(self):
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        self._voice = comtypes.client.CreateObject("SAPI.SpVoice")
        self._voice.Volume = 100
        self._voice.Rate = -1
        self._on_word = None
        self._text = ""
        self._stopped = False

    def connect(self, _topic, callback) -> None:
        self._on_word = callback

    def say(self, text: str) -> None:
        self._text = text

    def runAndWait(self) -> None:
        self._stopped = False
        self._voice.Speak(self._text, 1)                # 1 = asynchronous
        while not self._voice.WaitUntilDone(100):
            if self._on_word:
                self._on_word()                         # may call stop()
            if self._stopped:
                break

    def stop(self) -> None:
        self._stopped = True
        self._voice.Speak("", 3)                        # 3 = asynchronous + purge


class SilentVoice:
    """Drop-in Voice that does nothing (headless/CI, or no speaker attached)."""

    def speak(self, text: str, interrupt: bool = True) -> None:
        pass

    def wait(self, timeout: float = 15.0) -> None:
        pass

    def stop(self) -> None:
        pass


class QuietVoice:
    """Wraps a voice and says nothing while `muted()` is true (quiet mode)."""

    def __init__(self, inner, muted):
        self.inner = inner
        self.muted = muted

    def speak(self, text: str, interrupt: bool = True) -> None:
        if not self.muted():
            self.inner.speak(text, interrupt=interrupt)

    def stop(self) -> None:
        getattr(self.inner, "stop", lambda: None)()

    def wait(self, timeout: float = 15.0) -> None:
        self.inner.wait(timeout)

    @property
    def busy(self) -> bool:
        return getattr(self.inner, "busy", False)

    @property
    def generation(self) -> int:
        return getattr(self.inner, "generation", 0)
