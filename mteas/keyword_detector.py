"""Keyword detection (FR1.x).

`inject()`/`take_inject()` is the simulated/test path (decision D1). `listen()`
is one live capture for `EmergencySystem.run_live`; it recognises through
mteas.speech, so it is offline unless Google was explicitly chosen. The product
listening loop is mteas.listener.Listener.
"""
from __future__ import annotations

from typing import Optional

from .configuration import Configuration


class KeywordDetector:
    def __init__(self, keyword: str = "help", engine: str = "vosk"):
        self.keyword = keyword
        self.engine = engine          # "google" here means a person chose it
        self._inject: Optional[str] = None
    def inject(self, phrase: Optional[str] = None) -> str:
        """Simulate hearing a phrase (simulated / test mode)."""
        self._inject = phrase if phrase is not None else self.keyword
        return self._inject

    def take_inject(self) -> Optional[str]:
        phrase = self._inject
        self._inject = None
        return phrase

    def listen(self, duration_s: int = 5) -> Optional[str]:
        """Record for `duration_s` seconds and recognise. RuntimeError if speech is unavailable."""
        from .listener import PyAudioStream
        from .speech import SpeechRecogniser
        cfg = Configuration(keyword=self.keyword)
        cfg.choose_engine(self.engine)
        recogniser = SpeechRecogniser(cfg)
        problem = recogniser.problem()
        if problem:
            raise RuntimeError(problem)
        stream = PyAudioStream(cfg)
        try:
            blocks = int(duration_s * cfg.mic_sample_rate / cfg.mic_block_size)
            frames = [stream.read(cfg.mic_block_size) for _ in range(blocks)]
        finally:
            stream.close()
        return recogniser(frames, cfg.mic_sample_rate) or None
