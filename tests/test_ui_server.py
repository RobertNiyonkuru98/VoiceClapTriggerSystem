"""UI bridge tests: fake engine/client, no mic, no network beyond loopback."""
import json
import os
import tempfile
import time
import unittest

from mteas.configuration import ConfigStore
from mteas.voice import SilentVoice
from pi.node import Node
from pi.ui_server import UiBridge, UiServer, mask_token, origin_allowed

try:
    from websockets.sync.client import connect
    from websockets.exceptions import InvalidStatus
except ImportError:                                        # pragma: no cover
    connect = None

TOKEN = "dev_0123456789abcdef"


class FakeClient:
    base_url = "http://fake"
    device_token = TOKEN

    def __init__(self):
        self.calls = []
        self.spooled = 2

    def send(self, payload):
        self.calls.append(("send", payload))
        return True, "delivered", False

    def heartbeat(self):
        self.calls.append(("heartbeat",))
        return True, "ok", False

    def flush_spool(self):
        self.calls.append(("flush",))
        return 0

    def pending(self):
        return self.spooled


class ExplodingClient(FakeClient):
    def __getattribute__(self, name):
        if name in ("send", "heartbeat", "flush_spool", "pending"):
            raise AssertionError(f"backend client used: {name}")
        return super().__getattribute__(name)


def make_node(client=None):
    store = ConfigStore.default()
    store.current.device_token = TOKEN
    d = tempfile.mkdtemp()
    node = Node(store, client or FakeClient(), SilentVoice(), os.path.join(d, "ev.log"))
    return node, d


def collector():
    out = []
    return out, out.append


def wait_for(pred, t=3.0):
    end = time.time() + t
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.02)
    return False


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.node, self.dir = make_node()
        self.bridge = UiBridge(self.node, config_path=os.path.join(self.dir, "cfg.json"))
        self.bridge.start()
        self.addCleanup(self.bridge.close)

    def test_initial_snapshot(self):
        types = [m["type"] for m in self.bridge.snapshot()]
        self.assertEqual(types, ["state", "link", "spool", "config"])
        snap = {m["type"]: m for m in self.bridge.snapshot()}
        self.assertEqual(snap["state"]["state"], "idle")
        self.assertEqual(snap["state"]["required"], 2)
        self.assertEqual(snap["spool"]["count"], 2)
        self.assertEqual(snap["config"]["config"]["keyword"], "help")

    def test_cancel_reaches_engine(self):
        out, reply = collector()
        sunk, sink = collector()
        self.bridge.add_sink(sink)
        with self.node.lock:
            self.node.system.inject_keyword("help")
            self.node.system.inject_claps(2)
            self.node.system.inject_modifier("fire")
        self.assertTrue(self.node.system.alert.is_active())
        self.bridge.handle_message('{"type":"cancel"}', reply)
        self.assertFalse(self.node.system.alert.is_active())
        states = [m["state"] for m in sunk if m["type"] == "state"]
        self.assertIn("countdown", states)
        self.assertIn("cancelled", states)
        self.assertEqual(out, [])                       # no error replied

    def test_countdown_state_numbers(self):
        sunk, sink = collector()
        self.bridge.add_sink(sink)
        with self.node.lock:
            self.node.system.inject_keyword("help")
            self.node.system.inject_claps(2)
            self.node.system.inject_modifier("fire")
            self.node.system.tick_countdown()
        cd = [m for m in sunk if m["type"] == "state" and m["state"] == "countdown"][-1]
        self.assertEqual(cd["countdown_total"], 10)
        self.assertEqual(cd["countdown"], 9)
        self.assertEqual(cd["category"], "fire")

    def test_token_masking(self):
        self.assertEqual(mask_token(TOKEN), "*" * (len(TOKEN) - 4) + TOKEN[-4:])
        self.assertEqual(mask_token("abcd"), "****")
        self.assertEqual(mask_token(""), "")
        out, reply = collector()
        self.bridge.handle_message('{"type":"get_config"}', reply)
        blob = json.dumps(out + self.bridge.snapshot())
        self.assertNotIn(TOKEN, blob)
        self.assertIn(TOKEN[-4:], blob)
        # set a new token: write-only, never echoed
        new = "dev_newsecrettoken9999"
        sunk, sink = collector()
        self.bridge.add_sink(sink)
        self.bridge.handle_message(json.dumps({"type": "set_config", "config": {"device_token": new}}), reply)
        self.assertEqual(self.node.cfg.device_token, new)
        self.assertEqual(self.node.client.device_token, new)
        self.assertNotIn(new, json.dumps(sunk + out))
        self.assertIn("9999", json.dumps(sunk))

    def test_set_config_persists_and_validates(self):
        out, reply = collector()
        self.bridge.handle_message(json.dumps({"type": "set_config", "config": {
            "keyword": "Rescue", "required_claps": 3, "countdown_seconds": 6}}), reply)
        self.assertEqual(self.node.cfg.keyword, "rescue")
        self.assertEqual(self.node.cfg.clap_pattern, 3)
        self.assertEqual(self.node.system.keyword.keyword, "rescue")
        saved = ConfigStore.load(os.path.join(self.dir, "cfg.json"))
        self.assertEqual(saved.current.countdown_seconds, 6)
        self.bridge.handle_message(json.dumps({"type": "set_config", "config": {
            "required_claps": 0, "bogus": 1}}), reply)
        self.assertEqual(out[-1]["kind"], "error")
        self.assertEqual(self.node.cfg.clap_pattern, 3)   # rejected as a whole

    def test_bad_input_yields_error_events(self):
        for raw in ["not json", "[]", '{"no":"type"}', '{"type":"nope"}', '{"type":"inject_claps","count":"x"}',
                    '{"type":"inject_keyword"}', '{"type":"set_config"}', b"\x00\x01", '{"type":"__init__"}']:
            out, reply = collector()
            self.bridge.handle_message(raw, reply)
            self.assertEqual(len(out), 1, raw)
            self.assertEqual((out[0]["type"], out[0]["kind"]), ("event", "error"), raw)

    def test_inject_flow(self):
        out, reply = collector()
        h = self.bridge.handle_message
        h('{"type":"inject_keyword","phrase":"help"}', reply)
        h('{"type":"inject_claps","count":2}', reply)
        h('{"type":"inject_modifier","phrase":"fire"}', reply)
        self.assertTrue(self.node.system.alert.is_active())
        self.assertEqual(out, [])
        self.bridge.handle_message('{"type":"cancel"}', reply)

    def test_test_alert_never_calls_backend(self):
        node, _ = make_node(ExplodingClient())
        bridge = UiBridge(node)
        bridge.start()
        self.addCleanup(bridge.close)
        out, reply = collector()
        bridge.handle_message('{"type":"test_alert"}', reply)
        self.assertTrue(wait_for(lambda: out))
        self.assertEqual(out[0]["type"], "test_result")
        self.assertTrue(out[0]["ok"], out)
        self.assertFalse(node.system.alert.is_active())
        self.assertEqual(node.system.state, "IDLE")       # real engine untouched
        self.assertEqual(node._posts, [])

    def test_link_check_uses_heartbeat_only(self):
        fc = FakeClient()
        seen = {}
        bridge = UiBridge(self.node, client_factory=lambda u, t: seen.update(u=u, t=t) or fc)
        out, reply = collector()
        bridge.handle_message('{"type":"link_check","backend_url":"http://x.test/","device_token":"tok"}', reply)
        self.assertTrue(wait_for(lambda: out))
        self.assertEqual(out[0], {"type": "link_result", "ok": True, "household": None, "error": None})
        self.assertEqual(fc.calls, [("heartbeat",)])
        out2, reply2 = collector()
        bridge.handle_message('{"type":"link_check","backend_url":"ftp://x","device_token":"tok"}', reply2)
        self.assertFalse(out2[0]["ok"])

    def test_link_follows_node_heartbeat_log(self):
        import logging
        sunk, sink = collector()
        self.bridge.add_sink(sink)
        logging.getLogger("mteas.node").info("heartbeat: %s", "ok")
        logging.getLogger("mteas.node").warning("heartbeat: %s", "unreachable (X)")
        self.assertEqual([m["status"] for m in sunk if m["type"] == "link"], ["linked", "offline"])

    def test_calibrate_and_mics_use_injected_hardware(self):
        bridge = UiBridge(self.node, mic_lister=lambda: [{"id": "0", "name": "Fake"}],
                          ambient_reader=lambda cfg, lvl: [lvl(100.0) or 100.0] * 5)
        out, reply = collector()
        bridge.handle_message('{"type":"list_mics"}', reply)
        bridge.handle_message('{"type":"calibrate"}', reply)
        self.assertTrue(wait_for(lambda: any(m.get("status") == "done" for m in out)))
        self.assertIn({"type": "mics", "devices": [{"id": "0", "name": "Fake"}]}, out)


class OriginTests(unittest.TestCase):
    def test_origin_rules(self):
        for ok in (None, "http://localhost:5173", "http://127.0.0.1:3000", "http://localhost"):
            self.assertTrue(origin_allowed(ok), ok)
        for bad in ("https://evil.example", "http://localhost.evil.com", "http://127.0.0.1.evil.com:80",
                    "http://evil.example:5173", "null", "https://localhost:5173"):
            self.assertFalse(origin_allowed(bad), bad)


@unittest.skipIf(connect is None, "websockets not installed")
class ServerTests(unittest.TestCase):
    def setUp(self):
        self.node, self.dir = make_node()
        self.server = UiServer(UiBridge(self.node), port=0)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.url = f"ws://127.0.0.1:{self.server.port}/ws"

    def test_connect_gets_snapshot_and_handles_bad_json(self):
        with connect(self.url, origin="http://localhost:5173") as ws:
            got = [json.loads(ws.recv(timeout=3))["type"] for _ in range(4)]
            self.assertEqual(got, ["state", "link", "spool", "config"])
            ws.send("{{{")
            msg = json.loads(ws.recv(timeout=3))
            self.assertEqual((msg["type"], msg["kind"]), ("event", "error"))
            ws.send('{"type":"get_config"}')
            self.assertEqual(json.loads(ws.recv(timeout=3))["type"], "config")

    def test_foreign_origin_rejected(self):
        with self.assertRaises(InvalidStatus) as cm:
            connect(self.url, origin="https://evil.example")
        self.assertEqual(cm.exception.response.status_code, 403)

    def test_binds_loopback_only(self):
        with self.assertRaises(ValueError):
            UiServer(UiBridge(self.node), host="0.0.0.0")

    def test_engine_event_is_broadcast(self):
        with connect(self.url) as ws:
            for _ in range(4):
                ws.recv(timeout=3)
            with self.node.lock:
                self.node.system.inject_keyword("help")
            kinds = []
            for _ in range(2):
                m = json.loads(ws.recv(timeout=3))
                kinds.append(m.get("kind") or m.get("state"))
            self.assertIn("keyword", kinds)
            self.assertIn("collecting_claps", kinds)


if __name__ == "__main__":
    unittest.main()
