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
        self._seq = self._playing = self._cut = 0
        try:
            import pyttsx3
            e = pyttsx3.init()
            e.setProperty("volume", 1.0)
            e.setProperty("rate", 150)
            self._engine = e
            try:                        # lets stop() cut a sentence from the speech thread itself
                e.connect("started-word", self._on_word)
            except Exception:
                pass
            _threading.Thread(target=self._worker, daemon=True).start()
        except Exception as exc:
            self._engine = None
            log.warning("Speech is off: text-to-speech could not start (%s: %s)",
                        type(exc).__name__, exc)

    def _on_word(self, *_args, **_kw) -> None:
        if self._playing <= self._cut:
            self._engine.stop()

    def _worker(self) -> None:
        while True:
            item = self._q.get()
            if item is None:
                self._q.task_done()
                return
            self._playing, text = item
            try:
                if self._playing > self._cut:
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
            self._flush()
        self.generation += 1
        self._seq += 1
        self._q.put((self._seq, text))

    def _flush(self) -> None:
        while not self._q.empty():
            try:
                self._q.get_nowait()
                self._q.task_done()
            except Exception:
                break

    def stop(self) -> None:
        """Drop queued speech and cut the current sentence at the next word (best effort)."""
        if self._engine is None:
            return
        self._cut = self._seq
        self._flush()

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
