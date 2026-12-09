"""pi.node.Node resilience tests (no mic, no GPIO, fake backend client)."""
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

from mteas.configuration import ConfigStore
from mteas.voice import SilentVoice
from pi.node import Node


class FakeClient:
    base_url = "http://fake"

    def __init__(self):
        self.sent = []
        self.flush_calls = 0
        self.heartbeat_calls = 0
        self.flush_done = threading.Event()
        self.hb_done = threading.Event()

    def send(self, payload):
        self.sent.append(payload)
        return True, "delivered", False

    def flush_spool(self):
        self.flush_calls += 1
        if self.flush_calls == 1:
            raise RuntimeError("boom")
        self.flush_done.set()
        return 0

    def heartbeat(self):
        self.heartbeat_calls += 1
        if self.heartbeat_calls == 1:
            raise RuntimeError("boom")
        self.hb_done.set()
        return True, "ok", False


def make_node():
    store = ConfigStore.default()
    client = FakeClient()
    node = Node(store, client, SilentVoice(), tempfile.mktemp(suffix=".log"))
    return node, client


class NodeTests(unittest.TestCase):
    def test_shutdown_during_countdown_sends_the_alert(self):
        node, client = make_node()
        node.system.inject_keyword("x")
        node.system.inject_claps(node.cfg.clap_pattern)
        node.system.inject_modifier("fire")
        self.assertTrue(node.system.alert.is_active())
        self.assertTrue(node.flush_pending_alert())
        node.drain()
        self.assertEqual([p["outcome"] for p in client.sent], ["activated"])
        self.assertEqual(client.sent[0]["category"], "fire")
        self.assertFalse(node.system.alert.is_active())
        self.assertFalse(node.flush_pending_alert())      # idempotent, nothing pending
        node.drain()
        self.assertEqual(len(client.sent), 1)

    def test_shutdown_when_idle_sends_nothing(self):
        node, client = make_node()
        self.assertFalse(node.flush_pending_alert())
        self.assertEqual(client.sent, [])

    def test_flusher_and_heartbeat_survive_exceptions(self):
        node, client = make_node()
        node.flush_interval = node.heartbeat_interval = 0.01
        ts = [threading.Thread(target=node._spool_flusher, daemon=True),
              threading.Thread(target=node._heartbeat, daemon=True)]
        for t in ts:
            t.start()
        self.assertTrue(client.flush_done.wait(5), "flusher thread died after an exception")
        self.assertTrue(client.hb_done.wait(5), "heartbeat thread died after an exception")
        node.stop_event.set()
        for t in ts:
            t.join(5)

    def test_gpio_pin_factory_failure_falls_back(self):
        fake = types.ModuleType("gpiozero")

        def broken(*a, **k):
            raise RuntimeError("no pin factory")
        fake.Button = fake.LED = broken
        node, _ = make_node()
        with mock.patch.dict(sys.modules, {"gpiozero": fake}):
            node._setup_gpio(17, 27)                      # must not raise
        self.assertIsNone(node.led)


if __name__ == "__main__":
    unittest.main()
