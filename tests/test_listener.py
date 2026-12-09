"""Listener tests with a fake microphone and a fake clock (no audio, no network)."""
import array
import tempfile
import unittest

from mteas.configuration import ConfigStore
from mteas.emergency_system import EmergencySystem
from mteas.event_logger import EventLogger
from mteas.listener import Listener
from mteas.voice import SilentVoice

RATE, BLOCK = 8000, 400          # 50 ms blocks keep the tests fast
BD = BLOCK / RATE


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class FakeStream:
    """Returns PCM blocks whose loudness follows `loud(t)`; each read advances the clock."""

    def __init__(self, clock, loud):
        self.clock, self.loud = clock, loud

    def read(self, n, exception_on_overflow=True):
        amp = 20000 if self.loud(self.clock.t) else 50
        self.clock.t += BD
        return array.array("h", [amp] * n).tobytes()

    def close(self):
        pass


def make(claps_at=(), phrases=("jesus", "fire")):
    clock = FakeClock()
    store = ConfigStore.default()
    cfg = store.current
    cfg.keyword = "jesus"
    cfg.mic_sample_rate, cfg.mic_block_size = RATE, BLOCK
    cfg.modifier_window_seconds = 1.0
    cfg.clap_window_seconds = 3.0
    cfg.clap_pattern = 2
    cfg.countdown_seconds = 5
    log = EventLogger(tempfile.mktemp(suffix=".log"))
    system = EmergencySystem(store, log)
    system.clap.threshold = 1000
    state = {"phrases": list(phrases), "claps_at": claps_at, "t0": None}

    def loud(t):
        # claps are timed relative to the moment the clap window opens
        if state["t0"] is None:
            return False
        rel = t - state["t0"]
        return any(c <= rel < c + BD * 1.5 for c in state["claps_at"])

    def recognizer(frames, rate):
        return state["phrases"].pop(0) if state["phrases"] else ""

    listener = Listener(cfg, system, SilentVoice(), stream_factory=None,
                        recognizer=recognizer, clock=clock)
    listener._running = True
    stream = FakeStream(clock, loud)

    # open the clap window "now" the first time the keyword is accepted
    orig = system.inject_keyword
    def hooked(phrase=None):
        state["t0"] = clock.t + 3 * BD          # after the 3-block flush
        orig(phrase)
    system.inject_keyword = hooked
    return listener, system, stream, clock


class ListenerTests(unittest.TestCase):
    def test_full_chain_reaches_countdown_with_category(self):
        listener, system, stream, _ = make(claps_at=(0.3, 1.0))
        listener.run_cycle(stream)
        self.assertEqual(system.state, "COUNTDOWN")
        self.assertTrue(system.alert.is_active())
        self.assertEqual(system._pending_category, "fire")
        self.assertEqual(system._pending_claps, 2)

    def test_no_keyword_stays_idle(self):
        listener, system, stream, _ = make(phrases=("hello there",))
        listener.run_cycle(stream)
        self.assertEqual(system.state, "IDLE")

    def test_too_few_claps_resets(self):
        listener, system, stream, _ = make(claps_at=(0.3,))
        listener.run_cycle(stream)
        self.assertEqual(system.state, "IDLE")
        self.assertFalse(system.alert.is_active())

    def test_silent_modifier_falls_back_to_clap_count_category(self):
        listener, system, stream, _ = make(claps_at=(0.3, 1.0), phrases=("jesus", ""))
        system.config.clap_category_map = {"2": "health"}
        listener.run_cycle(stream)
        self.assertEqual(system.state, "COUNTDOWN")        # must not be stuck in MODIFIER
        self.assertEqual(system._pending_category, "health")

    def test_calibration_sets_threshold_from_ambient(self):
        listener, system, stream, _ = make()
        listener.calibrate(stream)
        self.assertEqual(system.clap.threshold, listener.config.threshold)


if __name__ == "__main__":
    unittest.main()
