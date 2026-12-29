"""The questions after a delivered alert: matching, one repeat, priority, quiet mode."""
import threading
import time
import unittest

from mteas import messages
from mteas.conversation import Conversation, match_answer
from tests.test_listener import make as make_listener
from tests.test_safety_loop import FakeClient, expire, make_node, wait_for


class Client(FakeClient):
    def __init__(self, answers=True, **kw):
        super().__init__(**kw)
        self.answers = []
        self.status = {"id": 7, "status": "sent"}
        if answers:
            self.status["answers"] = {"hurt": None, "situation": None}

    def send_answer(self, event_id, q, a):
        self.answers.append((event_id, q, a))
        return True, False


class Voice:
    def __init__(self):
        self.lines, self.busy, self.generation, self.stopped = [], False, 0, 0

    def speak(self, text, interrupt=True):
        self.lines.append(text)
        self.generation += 1

    def stop(self):
        self.stopped += 1

    def wait(self, timeout=15.0):
        pass


SENT = {"type": "alert", "status": "sent", "event_id": 7, "unit": None}
HURT, WHAT = messages.QUESTIONS["hurt"], messages.QUESTIONS["situation"]


def make(client=None, answer_s=0.05, **kw):
    voice = Voice()
    c = Conversation(client or Client(), voice, answer_s=answer_s, tick=0.005, retry_s=0.01, **kw)
    return c, voice


def asking(c, q):
    return (c.listening_token() or (None, None))[1] == q


class Clock:
    """Time for the answer window that moves only when a test says so."""

    def __init__(self):
        self.t, self.reads = 0.0, 0

    def __call__(self):
        self.reads += 1
        return self.t

    def advance(self, seconds):
        """Move on, once the window that is waiting has set its deadline."""
        self.seen_by_window()
        self.t += seconds

    def seen_by_window(self):
        target = self.reads + 2
        assert wait_for(lambda: self.reads >= target), "no answer window is waiting"


def time_out(c, voice, clock, q, nth):
    """Let the answer time of the nth spoken asking of `q` run out."""
    line = messages.QUESTIONS[q]
    assert wait_for(lambda: voice.lines.count(line) == nth and asking(c, q)), (q, nth, voice.lines)
    clock.advance(c.answer_s + 0.01)


class Matching(unittest.TestCase):
    def test_fixed_words_only(self):
        self.assertEqual(match_answer("hurt", "Yes please"), "yes")
        self.assertEqual(match_answer("hurt", "no one is hurt"), "no")
        self.assertEqual(match_answer("situation", "there is a fire"), "fire")
        self.assertEqual(match_answer("situation", "call a doctor"), "medical")
        for phrase in ("", None, "I know", "yesterday", "maybe"):
            self.assertIsNone(match_answer("hurt", phrase), phrase)

    def test_the_question_itself_is_never_an_answer(self):
        for q, line in messages.QUESTIONS.items():
            self.assertIsNone(match_answer(q, line))


class Talk(unittest.TestCase):
    def test_each_question_twice_then_no_answer(self):
        client = Client()
        c, voice = make(client)
        c.on_alert(SENT)
        self.assertTrue(wait_for(lambda: len(client.answers) == 2))
        self.assertEqual(voice.lines, [HURT, HURT, WHAT, WHAT])
        self.assertEqual(client.answers, [(7, "hurt", "no_answer"), (7, "situation", "no_answer")])
        self.assertTrue(wait_for(lambda: c.snapshot() is None))

    def test_answers_go_as_they_come_and_frames_follow(self):
        client, frames = Client(), []
        c, voice = make(client, answer_s=5)
        c.on_change(frames.append)
        c.on_alert(SENT)
        c.on_alert(SENT)                                    # a repeat starts nothing new
        self.assertTrue(wait_for(lambda: asking(c, "hurt")))
        self.assertFalse(c.answer("situation", "fire"))     # not being asked
        self.assertFalse(c.answer("hurt", "fire"))
        self.assertTrue(c.answer("hurt", "yes"))
        self.assertTrue(wait_for(lambda: client.answers == [(7, "hurt", "yes")]))
        self.assertTrue(wait_for(lambda: asking(c, "situation")))
        self.assertTrue(c.heard(c.listening_token(), "fire"))
        self.assertTrue(wait_for(lambda: c.snapshot() is None and len(client.answers) == 2
                                 and len(frames) == 3))     # the last frame follows the state
        self.assertEqual(voice.lines, [HURT, WHAT])
        self.assertEqual([f["q"] for f in frames], ["hurt", "situation", None])

    def test_older_backend_is_asked_nothing(self):
        client = Client(answers=False)
        c, voice = make(client)
        c.on_alert(SENT)
        time.sleep(0.1)
        self.assertEqual((voice.lines, client.answers, c.snapshot()), ([], [], None))

    def test_status_speech_interrupts_and_the_question_comes_back(self):
        client, clock = Client(), Clock()
        c, voice = make(client, answer_s=0.3, clock=clock)
        c.on_alert(SENT)
        self.assertTrue(wait_for(lambda: asking(c, "hurt")))
        voice.busy = True                                   # a status line is playing
        c.interrupt()
        self.assertIsNone(c.listening_token())              # never listen over speech
        time.sleep(0.05)
        self.assertEqual(voice.lines, [HURT])
        voice.busy = False
        time_out(c, voice, clock, "hurt", 2)
        time_out(c, voice, clock, "situation", 1)
        time_out(c, voice, clock, "situation", 2)
        self.assertTrue(wait_for(lambda: len(client.answers) == 2))
        self.assertEqual(voice.lines.count(HURT), 2)        # never more than the one repeat

    def test_closed_alert_stops_without_sending(self):
        client = Client()
        c, _ = make(client, answer_s=5)
        c.on_alert(SENT)
        self.assertTrue(wait_for(lambda: asking(c, "hurt")))
        c.on_alert({"status": "false_alarm", "event_id": 7})
        time.sleep(0.05)
        self.assertEqual((client.answers, c.snapshot()), ([], None))

    def test_a_stale_capture_is_ignored(self):
        c, _ = make(answer_s=5)
        c.on_alert(SENT)
        self.assertTrue(wait_for(lambda: asking(c, "hurt")))
        token = c.listening_token()
        c.answer("hurt", "no")
        self.assertFalse(c.heard(token, "yes"))


class NodeQuiet(unittest.TestCase):
    def setUp(self):
        self.node, self.voice = make_node(Client())
        self.node.conversation.tick = 0.005
        self.node.conversation.answer_s = 5
        self.addCleanup(self.node.stop_event.set)

    def test_delivery_is_followed_by_the_question_on_voice(self):
        self.node.button()
        expire(self.node)
        self.assertTrue(wait_for(lambda: HURT in self.voice.lines))
        self.assertLess(self.voice.lines.index(messages.DELIVERED), self.voice.lines.index(HURT))

    def test_quiet_silences_this_alert_only(self):
        self.node.button()
        self.node.set_quiet(True)
        spoken = len(self.voice.lines)
        self.assertTrue(self.node.listening_muted())
        expire(self.node)
        self.assertTrue(wait_for(lambda: self.node.conversation.snapshot() is not None))
        time.sleep(0.05)
        self.assertEqual(len(self.voice.lines), spoken)     # screen only
        with self.node.follower._lock:
            self.node.follower._set("resolved", messages.RESOLVED)
        self.assertEqual((self.node.quiet, len(self.voice.lines)), (False, spoken))

    def test_cancel_under_quiet_stays_silent(self):
        self.node.button()
        self.node.set_quiet(True)
        spoken = len(self.voice.lines)
        self.node.cancel()
        self.node.drain()
        self.assertEqual(len(self.voice.lines), spoken)
        self.assertFalse(self.node.quiet)

    def test_quiet_setting_still_lets_a_trigger_be_heard(self):
        self.node.cfg.quiet_alerts = True
        self.assertFalse(self.node.listening_muted())
        self.node.button()
        self.assertTrue(self.node.listening_muted())
        self.assertEqual(self.voice.lines, [])


class ListenerSide(unittest.TestCase):
    """The listener takes answers, never a trigger, and never hears us."""

    def test_answer_window_feeds_the_conversation_not_the_engine(self):
        heard = []

        class Talking:
            token = (1, "hurt")

            def listening_token(self):
                return self.token

            def heard(self, token, phrase):
                heard.append((token, phrase))

        listener, system, stream = make_listener(phrases=["help yes"])[:3]
        listener.conversation = Talking()
        listener._running = True
        listener.run_cycle(stream)
        self.assertEqual(heard, [((1, "hurt"), "help yes")])
        self.assertEqual(system.state, "IDLE")

    def test_muted_records_and_recognises_nothing(self):
        calls = []
        listener, system, stream = make_listener(phrases=["help"])[:3]
        listener.recognizer = lambda f, r: calls.append(1) or "help"
        listener.muted = lambda: True
        listener._running = True
        listener.run_cycle(stream)
        self.assertEqual((calls, system.state), ([], "IDLE"))


if __name__ == "__main__":
    unittest.main()
