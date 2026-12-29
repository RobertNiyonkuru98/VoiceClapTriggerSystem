"""Stage C, "when activation fails": guided retry, practice mode and silent help.

Fake microphone, voice and backend client throughout: nothing real is used."""
import threading
import time
import unittest

from mteas import messages
from mteas.practice import Practice
from pi.ui_server import UiBridge
from tests.test_listener import BD, FakeStream, make as make_listener
from tests.test_safety_loop import FakeClient, expire, wait_for
from tests.test_safety_loop import make_node as _make_node

_nodes = []


def make_node(client=None):
    node, voice = _make_node(client)
    _nodes.append(node)
    return node, voice


def tearDownModule():
    """Leave no follower or conversation threads behind: other tests count threads."""
    for node in _nodes:
        node.stop_event.set()
    before = time.time()
    while time.time() - before < 3 and any(
            t.name in ("mteas-follow", "mteas-talk", "mteas-answer") for t in threading.enumerate()):
        time.sleep(0.02)


class RecordingClient(FakeClient):
    """Notes every call: in practice there must be none."""

    def __init__(self):
        super().__init__()
        self.calls = []

    def __getattribute__(self, name):
        value = object.__getattribute__(self, name)
        if callable(value) and not name.startswith("_"):
            object.__getattribute__(self, "calls").append(name)
        return value


# ------------------------------------------------------------ guided retry
def voice_run(windows, phrases, clap_pattern=2):
    """A listener cycle where `windows[i]` are the clap times of the i-th attempt."""
    listener, system, stream, clock = make_listener(claps_at=windows[0], phrases=phrases)
    system.config.clap_pattern = clap_pattern
    times = {"t0": None, "i": 0}

    def loud(t):
        if times["t0"] is None or times["i"] >= len(windows):
            return False
        return any(c <= t - times["t0"] < c + BD * 1.5 for c in windows[times["i"]])

    stream.loud = loud
    events = []

    def watch(name, data):
        events.append((name, data))
        if name == "keyword":
            times["t0"] = clock.t + 3 * BD
        elif name == "retry":
            times.update(t0=clock.t + 3 * BD, i=times["i"] + 1)

    system.on(watch)
    sent = []
    system.dispatch_fn = sent.append
    listener.run_cycle(stream)
    return system, events, sent


def names(events):
    return [n for n, _ in events]


TWO = (0.3, 1.0)


class GuidedRetry(unittest.TestCase):
    def test_wrong_count_then_right_needs_no_keyword(self):
        system, events, sent = voice_run([(0.3,), TWO], ("jesus", "fire"))
        self.assertEqual(system.state, "COUNTDOWN")
        self.assertEqual(system._pending_category, "fire")
        self.assertEqual(names(events).count("keyword"), 1)
        self.assertEqual(dict(events)["retry"], {"reason": "claps", "count": 1, "required": 2})

    def test_missed_claps_then_right(self):
        system, events, _ = voice_run([(), TWO], ("jesus", ""))
        self.assertEqual(system.state, "COUNTDOWN")
        self.assertEqual(dict(events)["retry"]["count"], 0)

    def test_unrecognised_word_asks_for_the_claps_again(self):
        system, events, _ = voice_run([TWO, TWO], ("jesus", "bananas", "police"))
        self.assertEqual(system.state, "COUNTDOWN")
        self.assertEqual(system._pending_category, "danger")
        self.assertEqual(dict(events)["retry"]["reason"], "word")

    def test_only_one_retry_and_nothing_is_ever_sent(self):
        for windows, phrases in (([(0.3,), (0.3,), TWO], ("jesus",)),
                                 ([TWO, TWO, TWO], ("jesus", "bananas", "bananas")),
                                 ([(), TWO, TWO], ("jesus", "bananas")),
                                 ([TWO, (), TWO], ("jesus", "bananas"))):
            with self.subTest(phrases=phrases, windows=windows):
                system, events, sent = voice_run(windows, phrases)
                self.assertEqual(system.state, "IDLE")
                self.assertFalse(system.alert.is_active())
                self.assertNotIn("countdown_start", names(events))
                self.assertEqual(sent, [])
                self.assertEqual(names(events).count("retry"), 1)
                self.assertEqual(names(events).count("attempt_failed"), 1)

    def test_the_next_keyword_gets_its_own_retry(self):
        node, _ = make_node()
        for _ in range(2):
            node.system.inject_keyword()
            node.system.inject_claps(1)
            self.assertEqual(node.system.state, "CLAP_VERIFY")
            node.system.inject_claps(1)
            self.assertEqual(node.system.state, "IDLE")

    def test_the_device_says_what_went_wrong_then_how_to_use_help(self):
        node, voice = make_node()
        node.system.inject_keyword()
        node.system.inject_claps(1)
        self.assertEqual(voice.lines[-1], "I heard 1 clap. Clap 2 times again.")
        node.system.inject_claps(2)
        node.system.inject_modifier("bananas")
        self.assertEqual(voice.lines[-1], messages.ATTEMPT_FAILED)
        self.assertIn("HELP", voice.lines[-1])
        self.assertEqual(node.client.sent, [])
        for line in voice.lines:
            self.assertNotIn("help is", line.lower())

    def test_a_button_is_not_held_up_by_a_retry(self):
        node, _ = make_node()
        node.system.inject_keyword()
        node.system.inject_claps(0)
        node.button()
        self.assertEqual(node.system.state, "COUNTDOWN")
        expire(node)
        self.assertEqual(len(node.client.sent), 1)

    def test_the_screen_is_told_and_then_told_to_forget(self):
        node, _ = make_node()
        bridge = UiBridge(node)
        bridge.start()
        self.addCleanup(bridge.close)
        frames = []
        bridge.add_sink(frames.append)
        attempts = lambda: [f.get("stage") for f in frames if f["type"] == "attempt"]
        node.system.inject_keyword()
        node.system.inject_claps(1)
        self.assertEqual(attempts(), ["retry"])
        node.system.inject_claps(2)
        self.assertEqual(attempts(), ["retry", None])
        node.system.inject_modifier("bananas")
        self.assertEqual(attempts(), ["retry", None, "failed"])
        self.assertIn("failed", [f.get("stage") for f in bridge.snapshot()])
        node.button()
        self.assertEqual(attempts()[-1], None)


# ----------------------------------------------------------- practice mode
class PracticeMode(unittest.TestCase):
    def setUp(self):
        self.client = RecordingClient()
        self.node, self.voice = make_node(self.client)
        self.node.practice.sending_s = self.node.practice.waiting_s = 0.02
        self.addCleanup(self.node.end_practice)
        self.stages = []
        self.node.practice.on_change(lambda m: self.stages.append(m.get("stage", "off")))
        self.assertTrue(self.node.start_practice())
        self.client.calls.clear()

    def assert_nothing_left_the_device(self):
        self.node.drain()
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.client.sent, [])
        self.assertIsNone(self.node.follower.snapshot())
        self.assertIsNone(self.node.conversation.snapshot())

    def test_it_is_said_out_loud(self):
        self.assertEqual(self.voice.lines[-1], messages.PRACTICE_ON)
        self.node.button("fire")
        self.assertIn(messages.PRACTICE_REMINDER, self.voice.lines)

    def test_a_button_runs_the_whole_flow_and_sends_nothing(self):
        for service in (None, "police", "health", "fire"):
            with self.subTest(service):
                self.node.button(service)
                expire(self.node)
                self.assertTrue(wait_for(lambda: self.stages[-1] == "coming"))
        self.assertEqual(self.voice.lines[-1], messages.PRACTICE_COMING)
        self.assert_nothing_left_the_device()
        self.assertTrue(self.node.practice.active)

    def test_word_claps_and_retry_send_nothing(self):
        s = self.node.system
        s.inject_keyword()
        s.inject_claps(1)
        s.inject_claps(2)
        s.inject_modifier("fire")
        expire(self.node)
        self.assertIn("sending", self.stages)
        self.assert_nothing_left_the_device()

    def test_stop_is_rehearsed_too(self):
        self.node.button()
        self.node.cancel()
        self.assertEqual(self.stages[-1], "cancelled")
        self.assertEqual(self.voice.lines[-1], messages.PRACTICE_CANCELLED)
        self.assertNotIn(messages.CANCELLED, self.voice.lines)
        self.assert_nothing_left_the_device()

    def test_this_is_real_leaves_practice_and_sends(self):
        self.node.button()                        # a rehearsal is counting
        self.node.real_help()
        self.assertFalse(self.node.practice.active)
        self.assertFalse(self.node.system.practice)
        self.assertNotIn(messages.PRACTICE_ENDED, self.voice.lines)
        expire(self.node)
        self.assertEqual([p["outcome"] for p in self.client.sent], ["activated"])

    def test_keeping_the_help_button_down_is_real(self):
        self.node.button()                        # gpiozero: the press...
        self.node.help_held()                     # ...then still down 2 s later
        expire(self.node)
        self.assertEqual(len(self.client.sent), 1)

    def test_outside_practice_holding_changes_nothing(self):
        self.node.end_practice()
        self.node.button()
        self.node.system.tick_countdown()
        self.node.help_held()
        self.assertEqual(self.node.system.alert.remaining, 2)

    def test_shutting_down_mid_rehearsal_sends_nothing(self):
        self.node.button()
        self.assertFalse(self.node.flush_pending_alert())
        self.assert_nothing_left_the_device()

    def test_ending_mid_countdown_drops_it(self):
        self.node.button()
        self.node.end_practice()
        self.assertFalse(self.node.system.alert.is_active())
        self.assertEqual(self.voice.lines[-1], messages.PRACTICE_ENDED)
        self.assert_nothing_left_the_device()
        self.node.button()                        # and HELP is real again
        expire(self.node)
        self.assertEqual(len(self.client.sent), 1)

    def test_it_ends_by_itself(self):
        self.node.end_practice()
        self.node.practice.duration_s = 0.05
        self.node.start_practice()
        self.assertTrue(wait_for(lambda: not self.node.practice.active))
        self.assertFalse(self.node.system.practice)
        self.assertEqual(self.node.practice.frame(), {"type": "practice", "on": False})

    def test_the_default_is_a_few_minutes(self):
        practice = Practice(lambda *a, **k: None, lambda: None)
        self.assertTrue(120 <= practice.duration_s <= 600)

    def test_the_screen_commands(self):
        bridge = UiBridge(self.node)
        bridge.start()
        self.addCleanup(bridge.close)
        frames = []
        bridge.add_sink(frames.append)
        self.assertIn("practice", [f["type"] for f in bridge.snapshot()])
        bridge.handle_message('{"type":"button"}', frames.append)
        self.assertTrue(self.node.system.practice_countdown)
        bridge.handle_message('{"type":"button","real":true}', frames.append)
        self.assertFalse(self.node.practice.active)
        self.assertTrue(self.node.system.alert.is_active())
        self.node.cancel()
        bridge.handle_message('{"type":"practice","on":true}', frames.append)
        self.assertTrue(self.node.practice.active)
        bridge.handle_message('{"type":"practice","on":false}', frames.append)
        self.assertFalse(self.node.practice.active)


class PracticeAndRealAlerts(unittest.TestCase):
    def test_refused_while_a_real_alert_is_counting_or_open(self):
        node, voice = make_node()
        node.button()
        self.assertFalse(node.start_practice())
        expire(node)
        self.assertFalse(node.start_practice())
        self.assertEqual(voice.lines[-1], messages.PRACTICE_NOT_NOW)
        self.assertEqual(len(node.client.sent), 1)

    def test_news_of_a_saved_real_alert_ends_practice(self):
        node, _ = make_node()
        node.start_practice()
        self.addCleanup(node.end_practice)
        node.follower.delivered("from-before-a-restart", 9)
        self.addCleanup(node.follower.stop_event.set)
        self.assertTrue(wait_for(lambda: not node.practice.active))


# ------------------------------------------------------------- silent help
class SilentHelp(unittest.TestCase):
    def test_no_sound_from_press_to_close(self):
        node, voice = make_node()
        node.button(silent=True)
        self.assertTrue(node.quiet)
        expire(node)
        self.assertEqual(len(node.client.sent), 1)
        self.assertTrue(wait_for(lambda: node.follower.snapshot() is not None))
        alert = node.follower._cur
        node.follower.apply_status(alert, {"id": 7, "status": "accepted", "responder_unit": "Police"})
        node.follower.apply_status(alert, {"id": 7, "status": "resolved"})
        self.assertEqual(voice.lines, [])
        self.assertFalse(node.quiet)                      # the next one has sound again

    def test_the_cancel_window_is_the_same_and_silent(self):
        node, voice = make_node()
        node.button(silent=True)
        self.assertEqual(node.system.alert.remaining, node.cfg.countdown_seconds)
        node.system.tick_countdown()
        node.cancel()
        node.drain()
        self.assertEqual(voice.lines, [])
        self.assertEqual([p["outcome"] for p in node.client.sent], ["cancelled"])
        self.assertFalse(node.quiet)

    def test_an_older_alert_closing_does_not_break_the_silence(self):
        node, voice = make_node()
        node.button()
        expire(node)
        older = node.follower._cur
        voice.lines.clear()
        node.button(silent=True)
        node.follower.apply_status(older, {"id": 7, "status": "resolved"})
        self.assertTrue(node.quiet)
        expire(node)
        self.assertEqual(voice.lines, [])

    def test_the_physical_button_needs_holding_and_acts_once(self):
        node, voice = make_node()
        node.silent_held()
        node.system.tick_countdown()
        node.silent_held()                                # still held: nothing new
        self.assertEqual(node.system.alert.remaining, 2)
        node.cancel()
        node.silent_held()                                # still down after STOP
        self.assertFalse(node.system.alert.is_active())
        node.silent_released()
        node.silent_held()
        self.assertTrue(node.system.alert.is_active())
        self.assertEqual(voice.lines, [])

    def test_in_practice_holding_rehearses_and_holding_on_is_real(self):
        node, voice = make_node()
        node.start_practice()
        voice.lines.clear()
        node.silent_held()
        self.assertTrue(node.system.practice_countdown)
        self.assertEqual(voice.lines, [])
        node.silent_held()
        self.assertFalse(node.practice.active)
        expire(node)
        self.assertEqual(len(node.client.sent), 1)
        self.assertEqual(voice.lines, [])

    def test_quiet_from_a_rehearsal_does_not_outlive_it(self):
        node, _ = make_node()
        node.start_practice()
        node.button(silent=True)
        node.end_practice()
        self.assertFalse(node.quiet)


if __name__ == "__main__":
    unittest.main()
