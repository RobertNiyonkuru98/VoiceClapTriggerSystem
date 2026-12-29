"""What the listener makes of claps and category words (synthetic audio, no mic)."""
import unittest

from tests.test_listener import BD, make


def run(claps_at, word="", required=2):
    listener, system, stream, _ = make(claps_at=claps_at, phrases=("jesus", word))
    system.config.clap_pattern = required
    events = []
    system.on(lambda name, data: events.append((name, data)))
    listener.run_cycle(stream)
    return system, events


def clap_count(events):
    return next(d["count"] for n, d in events if n in ("clap_ok", "clap_fail"))


class ClapCountingTests(unittest.TestCase):
    def test_counts_separate_claps(self):
        for times in ((), (0.3,), (0.3, 1.0), (0.3, 1.0, 1.7), (0.3, 1.0, 1.7, 2.4)):
            with self.subTest(claps=len(times)):
                _, events = run(times)
                self.assertEqual(clap_count(events), len(times))

    def test_double_transient_is_one_clap(self):
        system, events = run((0.3, 0.3 + 3 * BD))     # 150 ms apart: one clap
        self.assertEqual(clap_count(events), 1)
        self.assertFalse(system.alert.is_active())


class CategoryWordTests(unittest.TestCase):
    def test_spoken_word_picks_the_service(self):
        for word, category in (("police", "danger"), ("danger", "danger"),
                               ("fire", "fire"), ("smoke", "fire"),
                               ("ambulance", "health"), ("medical", "health")):
            with self.subTest(word=word):
                system, _ = run((0.3, 1.0), word)
                self.assertEqual(system._pending_category, category)

    def test_without_a_word_the_clap_count_picks_the_service(self):
        for times, category in (((0.3, 1.0), "health"), ((0.3, 1.0, 1.7), "fire"),
                                ((0.3, 1.0, 1.7, 2.4), "danger")):
            for word in ("", "the", "huh"):          # silence, or noise heard as a filler
                with self.subTest(claps=len(times), word=word):
                    system, _ = run(times, word)
                    self.assertEqual(system._pending_category, category)


if __name__ == "__main__":
    unittest.main()
