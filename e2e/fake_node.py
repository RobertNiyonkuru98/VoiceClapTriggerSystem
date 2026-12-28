"""The real headless node with a fake microphone (a tone) and a recogniser that
hears nothing, so browser tests can follow audio without any hardware."""
import array
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mteas.listener  # noqa: E402
from pi.node import main  # noqa: E402


class Microphone:
    def __init__(self, cfg, device_index=None):
        self.rate, self.n = cfg.mic_sample_rate, 0

    def read(self, n, exception_on_overflow=False):
        time.sleep(n / self.rate)
        start, self.n = self.n, self.n + n
        return array.array("h", (int(6000 * math.sin(2 * math.pi * 440 * i / self.rate))
                                 for i in range(start, self.n))).tobytes()

    def close(self):
        pass


class Deaf:
    def __init__(self, config):
        pass

    def __call__(self, frames, sample_rate):
        return ""


mteas.listener.PyAudioStream = Microphone
mteas.listener.SpeechRecogniser = Deaf
sys.exit(main())
