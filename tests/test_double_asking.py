"""The device never asks what it was already told, and asks at most twice."""
import unittest

from mteas import messages
from tests.test_conversation import HURT, SENT, WHAT, Client, Clock, asking, make, time_out
from tests.test_listener import make as make_listener
from tests.test_safety_loop import expire, make_node, wait_for


class NamedService(unittest.TestCase):
    def run_alert(self, start):
        client = Client()
        node, voice = make_node(client)
        node.conversation.tick = 0.005
        node.conversation.answer_s = 0.05
        self.addCleanup(node.stop_event.set)
        start(node)
        expire(node)
        self.assertTrue(wait_for(lambda: len(client.answers) == 2))
        self.assertTrue(wait_for(lambda: node.conversation.snapshot() is None))
        return voice.lines, {q: a for _, q, a in client.answers}

    def word(self, phrase, claps=2):
        def start(node):
            node.system.inject_keyword()
            node.system.inject_claps(claps)
            node.system.inject_modifier(phrase)
        return start

    def check_not_asked(self, start, known):
        lines, answers = self.run_alert(start)
        self.assertEqual((lines.count(HURT), lines.count(WHAT)), (2, 0))
        self.assertEqual(answers, {"hurt": "no_answer", "situation": known})

    def check_asked(self, start):
        lines, answers = self.run_alert(start)
        self.assertEqual((lines.count(HURT), lines.count(WHAT)), (2, 2))
        self.assertEqual(answers["situation"], "no_answer")

    def test_service_buttons(self):
        for service, known in (("police", "danger"), ("health", "medical"), ("fire", "fire")):
            with self.subTest(service):
                self.check_not_asked(lambda n: n.button(service), known)

    def test_spoken_service_word(self):
        for phrase, known in (("police", "danger"), ("health", "medical"), ("fire", "fire"),
                              ("help police fire", "fire")):
            with self.subTest(phrase):
                self.check_not_asked(self.word(phrase), known)

    def test_help_button_still_asks(self):
        self.check_asked(lambda n: n.button())

    def test_claps_without_a_word_still_ask(self):
        self.check_asked(self.word(None))

    def test_a_word_that_names_no_service_still_asks(self):
        self.check_asked(self.word("help"))


class AnswerCapture(unittest.TestCase):
    def test_no_repeat_while_an_answer_is_still_being_recognised(self):
        clock = Clock()
        c, voice = make(answer_s=0.05, clock=clock)
        c.on_alert(SENT)
        self.assertTrue(wait_for(lambda: asking(c, "hurt")))
        token = c.listening_token()
        capture = c.capture_started()
        clock.advance(0.2)                                  # well past the answer time
        clock.seen_by_window()                              # the window has looked and held on
        self.assertEqual(voice.lines, [HURT])
        self.assertTrue(c.heard(token, "yes"))
        c.capture_done(capture)
        self.assertTrue(wait_for(lambda: asking(c, "situation")))
        self.assertEqual(voice.lines.count(HURT), 1)

    def test_an_interrupted_second_asking_is_not_spoken_again(self):
        client, clock = Client(), Clock()
        c, voice = make(client, answer_s=0.1, clock=clock)
        c.on_alert(SENT)
        time_out(c, voice, clock, "hurt", 1)
        self.assertTrue(wait_for(lambda: voice.lines.count(HURT) == 2 and asking(c, "hurt")))
        c.interrupt()                                       # "a responder accepted"
        time_out(c, voice, clock, "hurt", 2)                # listens again, says nothing
        time_out(c, voice, clock, "situation", 1)
        time_out(c, voice, clock, "situation", 2)
        self.assertTrue(wait_for(lambda: len(client.answers) == 2))
        self.assertEqual(voice.lines.count(HURT), 2)

    def test_health_answers_what_is_happening(self):
        self.assertIn("health", messages.ANSWER_WORDS["situation"]["medical"])

    def test_following_recordings_keep_the_edges(self):
        sizes = []

        class Asking:
            def listening_token(self):
                return (1, "hurt")

            def heard(self, token, phrase):
                pass

        listener, _, stream, clock = make_listener()
        listener.recognizer = lambda frames, rate: sizes.append(len(frames)) or ""
        listener.conversation = Asking()
        listener._running = True
        listener.run_cycle(stream)
        before = clock.t
        listener.run_cycle(stream)
        self.assertGreater(sizes[1], sizes[0])              # the last second is heard again
        self.assertAlmostEqual(clock.t - before, 1.0, delta=0.1)   # and nothing is thrown away


if __name__ == "__main__":
    unittest.main()
