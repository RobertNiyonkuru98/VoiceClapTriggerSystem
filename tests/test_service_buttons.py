"""The three one-touch service buttons: same countdown and cancel path as HELP."""
import unittest

from mteas.voice import SilentVoice
from pi.ui_server import UiBridge

from test_ui_server import FakeClient, collector, make_node


class RecordingVoice(SilentVoice):
    def __init__(self):
        self.lines = []

    def speak(self, text, interrupt=True):
        self.lines.append(text)


class ServiceButtonTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.node, _ = make_node(self.client)
        self.voice = RecordingVoice()
        self.node.voice.inner = self.voice
        self.bridge = UiBridge(self.node)
        self.bridge.start()
        self.addCleanup(self.bridge.close)
        self.sunk, sink = collector()
        self.bridge.add_sink(sink)

    def press(self, frame):
        self.bridge.handle_message(frame, lambda m: self.fail(m))

    def expire(self):
        with self.node.lock:
            while self.node.system.alert.is_active():
                self.node.system.tick_countdown()
        self.node.drain()

    def sent(self):
        return [c[1] for c in self.client.calls if c[0] == "send"]

    def last(self, kind):
        return [m for m in self.sunk if m["type"] == kind][-1]

    def test_each_service_reaches_the_dispatch_payload(self):
        for service in ("police", "health", "fire"):
            self.press('{"type":"button","service":"%s"}' % service)
            self.assertTrue(self.node.system.alert.is_active())
            self.assertEqual(self.last("state")["service"], service)
            self.assertIn(f"Category: {service}.", self.voice.lines[-1])
            self.expire()
            payload = self.sent()[-1]
            self.assertEqual((payload["category"], payload["keyword"], payload["outcome"]),
                             (service, "button", "activated"))
            self.assertEqual(self.last("alert")["service"], service)

    def test_help_and_unknown_values_stay_as_before(self):
        for frame in ('{"type":"button"}', '{"type":"button","service":"army"}',
                      '{"type":"button","service":["fire"]}'):
            self.press(frame)
            self.assertNotIn("service", self.last("state"))
            self.expire()
            self.assertEqual(self.sent()[-1]["category"], "danger")
            self.assertNotIn("service", self.last("alert"))

    def test_cancel_sends_only_the_cancellation_record(self):
        self.press('{"type":"button","service":"fire"}')
        self.press('{"type":"cancel"}')
        self.node.drain()
        self.assertEqual([(p["outcome"], p["category"]) for p in self.sent()], [("cancelled", "fire")])

    def test_second_press_during_a_countdown_does_nothing(self):
        self.press('{"type":"button","service":"health"}')
        with self.node.lock:
            self.node.system.tick_countdown()
        remaining = self.node.system.alert.remaining
        self.press('{"type":"button","service":"fire"}')
        self.assertEqual(self.node.system.alert.remaining, remaining)
        self.expire()
        self.assertEqual([p["category"] for p in self.sent()], ["health"])

    def test_spoken_police_word_shows_the_police_sign(self):
        with self.node.lock:
            self.node.system.inject_keyword("help")
            self.node.system.inject_claps(2)
            self.node.system.inject_modifier("police")
        state = self.last("state")
        self.assertEqual((state["category"], state["service"]), ("danger", "police"))


if __name__ == "__main__":
    unittest.main()
