"""Non-blocking text-to-speech used by the GUI and the headless Pi node (Qt-free)."""
from __future__ import annotations

import logging

log = logging.getLogger("mteas.voice")


class Voice:
    """Non-blocking TTS feedback (decision D9). A daemon worker thread
    serializes all speech through one pyttsx3 engine so the GUI thread and
    the ListenerThread are never stalled. Call wait() in a background thread
    when the next step must not start until the prompt has finished."""

    def __init__(self):
        import queue as _queue
        import threading as _threading
        self._engine = None
        self._q = _queue.Queue()
        self.generation = 0      # bumps on every utterance (the listener checks it)
        try:
            import pyttsx3
            e = pyttsx3.init()
            e.setProperty("volume", 1.0)
            e.setProperty("rate", 150)
            self._engine = e
            _threading.Thread(target=self._worker, daemon=True).start()
        except Exception as exc:
            self._engine = None
            log.warning("Speech is off: text-to-speech could not start (%s: %s)",
                        type(exc).__name__, exc)

    def _worker(self) -> None:
        while True:
            text = self._q.get()
            if text is None:
                self._q.task_done()
                return
            try:
                self._engine.say(text)
                self._engine.runAndWait()
            except Exception:
                pass
            self._q.task_done()

    def speak(self, text: str, interrupt: bool = True) -> None:
        """Queue text for TTS. If interrupt=True, flush any stale pending
        utterances so the latest message plays as soon as possible."""
        if self._engine is None:
            return
        if interrupt:
            while not self._q.empty():
                try:
                    self._q.get_nowait()
                    self._q.task_done()
                except Exception:
                    break
        self.generation += 1
        self._q.put(text)

    @property
    def busy(self) -> bool:
        """True while something is queued or being spoken."""
        return self._q.unfinished_tasks > 0

    def wait(self, timeout: float = 15.0) -> None:
        """Block the calling thread until all queued speech has played.
        Safe to call from a background thread (e.g. ListenerThread) to
        ensure a prompt finishes before the next mic capture begins."""
        try:
            self._q.join()
        except Exception:
            import time as _t
            _t.sleep(timeout)


class SilentVoice:
    """Drop-in Voice that does nothing (headless/CI, or no speaker attached)."""

    def speak(self, text: str, interrupt: bool = True) -> None:
        pass

    def wait(self, timeout: float = 15.0) -> None:
        pass
