"""HELP three times (tied or injured hands): off by default, counted across recordings and
within one, never from the device's own voice, and then the usual cancellable countdown."""
import tempfile
import unittest

from mteas import messages
from mteas.configuration import Configuration, ConfigStore
from mteas.emergency_system import EmergencySystem
from mteas.event_logger import EventLogger
from mteas.listener import REPEAT_WINDOW_S, Listener
from mteas.voice import SilentVoice

from tests.test_listener import BD, BLOCK, RATE, FakeClock, FakeStream


class Rig:
    def __init__(self, phrases, on=True, claps=False, dispatch=None):
        self.clock = FakeClock()
        store = ConfigStore.default()
        cfg = self.cfg = store.current
        cfg.mic_sample_rate, cfg.mic_block_size = RATE, BLOCK
        cfg.modifier_window_seconds, cfg.clap_window_seconds = 1.0, 3.0
        cfg.countdown_seconds = 3
        cfg.help_three_times = on
        self.sent, self.events, self.said = [], [], []
        self.system = EmergencySystem(store, EventLogger(tempfile.mktemp(suffix=".log")),
                                      dispatch_fn=self.sent.append)
        self.system.clap.threshold = 1000
        self.system.on(lambda name, data: self.events.append((name, data)))
        self.voice = SilentVoice()
        self.voice.speak = lambda text, **kw: self.said.append(text)
        self.phrases = list(phrases)
        self.on_recognise = lambda: None
        window = []          # set once the clap prompt is said, to time the claps

        def loud(t):
            if not claps or not self.said:
                return False
            window.append(t) if not window else None
            return any(c <= t - window[0] < c + BD * 1.5 for c in (0.5, 1.5))

        def recogniser(frames, rate):
            self.on_recognise()
            return self.phrases.pop(0) if self.phrases else ""

        self.listener = Listener(cfg, self.system, self.voice, stream_factory=None,
                                 recognizer=recogniser, clock=self.clock)
        self.listener._running = True
        self.stream = FakeStream(self.clock, loud)

    def cycle(self, times=1):
        for _ in range(times):
            self.listener.run_cycle(self.stream)

    def countdown(self):
        return next((d for n, d in self.events if n == "countdown_start"), None)

    def run_out(self):
        while self.system.alert.is_active():
            self.system.tick_countdown()


class HelpThreeTimes(unittest.TestCase):
    def test_off_by_default_and_only_true_turns_it_on(self):
        self.assertIs(Configuration().help_three_times, False)
        self.assertIs(Configuration.from_dict({"help_three_times": "yes"}).help_three_times, False)
        self.assertIs(Configuration.from_dict({"help_three_times": True}).help_three_times, True)

    def test_off_means_claps_are_still_needed(self):
        rig = Rig(["help help help"], on=False)
        rig.cycle()
        self.assertIsNone(rig.countdown())
        self.assertFalse(rig.system.inject_repeat("help"))

    def test_three_in_one_utterance_counts_down_to_all_services(self):
        rig = Rig(["help help help", ""])
        rig.cycle()
        self.assertIsNone(rig.countdown()["category"])
        self.assertTrue(rig.system.alert.is_active(), "cancellable, not immediate")
        self.assertEqual(rig.sent, [])
        self.assertEqual(rig.said[0], messages.repeat_heard("help"))
        rig.run_out()
        self.assertIsNone(rig.sent[0]["category"])
        self.assertEqual(rig.sent[0]["clap_count"], 0)
        self.assertIsNone(rig.sent[0]["modifier_phrase"])

    def test_stop_cancels_it(self):
        rig = Rig(["help help help"])
        rig.cycle()
        self.assertTrue(rig.system.cancel())
        self.assertEqual(rig.sent, [])

    def test_counted_across_the_keyword_and_clap_recordings(self):
        rig = Rig(["help", "help help", "fire"])
        rig.cycle()
        self.assertEqual(rig.said[0], messages.keyword_heard(2, "help"))
        self.assertEqual(rig.countdown()["category"], "fire")

    def test_counted_over_the_retry_too(self):
        rig = Rig(["help", "help", "help", ""])
        rig.cycle()
        self.assertIsNotNone(rig.countdown())

    def test_help_again_names_no_service_and_nor_does_other_speech(self):
        for said in ("help", "help me", "banana", ""):
            rig = Rig(["help help help", said])
            rig.cycle()
            self.assertIsNone(rig.countdown()["category"], said)
        rig = Rig(["help help help", "help police"])
        rig.cycle()
        self.assertEqual(rig.countdown()["category"], "danger")

    def test_two_are_not_enough(self):
        rig = Rig(["help", "help", "", ""])
        rig.cycle()
        self.assertIsNone(rig.countdown())

    def test_old_ones_are_forgotten(self):
        rig = Rig([])
        self.assertFalse(rig.listener._said_enough("help help"))
        rig.clock.t += REPEAT_WINDOW_S + 1
        self.assertFalse(rig.listener._said_enough("help"))

    def test_similar_words_count_only_as_the_single_keyword_would(self):
        rig = Rig([])
        self.assertFalse(rig.listener._said_enough("hell held health hello hell"))
        self.assertTrue(rig.listener._said_enough("helpful helper helping"))

    def test_claps_work_as_before_with_it_on(self):
        rig = Rig(["help", "", "police"], claps=True)
        rig.cycle()
        self.assertEqual(rig.countdown()["category"], "danger")
        self.assertIn(messages.claps_heard(2), rig.said)

    def test_the_devices_own_voice_is_not_counted(self):
        rig = Rig(["help", "help help", "help help"])
        rig.voice.generation = 0
        original = rig.stream.read

        def read(n, **kw):
            if rig.said:                    # an announcement during every later recording
                rig.voice.generation += 1
            return original(n, **kw)
        rig.stream.read = read
        rig.cycle()
        self.assertIsNone(rig.countdown())

    def test_practice_rehearses_it_and_sends_nothing(self):
        rig = Rig(["help help help"])
        rig.system.practice = True
        rig.cycle()
        self.assertTrue(rig.countdown()["practice"])
        rig.run_out()
        self.assertEqual(rig.sent, [])

    def test_help_heard_in_practice_is_not_carried_into_real_use(self):
        rig = Rig([])
        rig.system.practice = True
        rig.listener._said_enough("help help")
        rig.system.practice = False
        self.assertFalse(rig.listener._said_enough("help"))

    def test_a_missed_clap_line_offers_it(self):
        self.assertEqual(messages.retry_claps(0, 2, "help"),
                         "I did not hear a clap. Clap 2 times again, or keep saying help.")
        self.assertEqual(messages.voice_name(messages.retry_claps(0, 2, "help")), "retry_claps")
        self.assertEqual(messages.voice_name(messages.keyword_heard(2, "help")), "keyword_heard_repeat")


if __name__ == "__main__":
    unittest.main()
