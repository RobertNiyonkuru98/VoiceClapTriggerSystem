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
    state = {"phrases": list(phrases), "claps_at": claps_at, "t0": None, "heard": False}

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

    # Time the claps from the first clap window after the keyword, not from the keyword:
    # with live listening on, a thread-dependent number of blocks is read in between.
    orig = system.inject_keyword
    def hooked(phrase=None):
        state["heard"] = True
        orig(phrase)
    system.inject_keyword = hooked
    capture = listener._capture_claps
    def timed(*args):
        if state["heard"]:
            state["heard"], state["t0"] = False, clock.t + 3 * BD     # after the 3-block flush
        return capture(*args)
    listener._capture_claps = timed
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

    def test_clap_progress_callback_gets_progress_and_status_does_not(self):
        listener, system, stream, _ = make(claps_at=(0.3, 1.0))
        status, progress = [], []
        listener.on_status = status.append
        listener.on_clap_progress = progress.append
        listener.run_cycle(stream)
        self.assertTrue(progress)
        self.assertRegex(progress[-1], r"^2 clap\(s\) detected - need 2 - \d+s left$")
        self.assertFalse([m for m in status if "clap(s) detected" in m])

    def test_clap_progress_defaults_to_on_status(self):
        listener, system, stream, _ = make(claps_at=(0.3, 1.0))
        status = []
        listener.on_status = status.append
        listener.run_cycle(stream)
        self.assertIn("2 clap(s) detected - need 2", status)

    def test_reset_mid_clap_capture_does_not_start_countdown(self):
        # e.g. CANCEL / an alert's reset() lands while the listener is capturing claps
        listener, system, stream, clock = make(claps_at=(0.3, 1.0))
        orig_read = stream.read
        fired = []

        def read(n, exception_on_overflow=True):
            if system.state == "CLAP_VERIFY" and clock.t > 1.5 and not fired:
                fired.append(1)
                system.reset()
            return orig_read(n, exception_on_overflow)
        stream.read = read
        listener.run_cycle(stream)
        self.assertTrue(fired)
        self.assertEqual(system.state, "IDLE")
        self.assertFalse(system.alert.is_active())

    def test_countdown_started_elsewhere_mid_capture_is_not_restarted(self):
        listener, system, stream, clock = make(claps_at=(0.3, 1.0))
        orig_read = stream.read
        fired = []

        def read(n, exception_on_overflow=True):
            if system.state == "CLAP_VERIFY" and clock.t > 1.5 and not fired:
                fired.append(1)
                system.inject_modifier("health")
                system.tick_countdown()
            return orig_read(n, exception_on_overflow)
        stream.read = read
        listener.run_cycle(stream)
        self.assertEqual(system._pending_category, "health")
        self.assertEqual(system.alert.remaining, 4)       # untouched: no second begin()

    def test_keyword_and_claps_during_active_countdown_do_not_restart_it(self):
        listener, system, stream, _ = make(claps_at=(0.3, 1.0))
        system.inject_keyword("jesus")
        system.inject_claps(2)
        system.inject_modifier("health")
        system.tick_countdown()
        system.tick_countdown()
        self.assertEqual(system.alert.remaining, 3)
        listener.run_cycle(stream)
        self.assertEqual(system.alert.remaining, 3)
        self.assertEqual(system._pending_category, "health")
        self.assertEqual(system.state, "COUNTDOWN")


if __name__ == "__main__":
    unittest.main()
