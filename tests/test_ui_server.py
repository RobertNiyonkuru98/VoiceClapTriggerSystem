"""UI bridge tests: fake engine/client, no mic, no network beyond loopback."""
import json
import logging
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

    whoami_result = (True, {"household_name": "Fake Home", "owner_name": "Fake Home",
                            "status": "online", "last_seen": None}, "ok", 200)

    def whoami(self):
        self.calls.append(("whoami",))
        return self.whoami_result

    def flush_spool(self):
        self.calls.append(("flush",))
        return 0

    def pending(self):
        return self.spooled


class ExplodingClient(FakeClient):
    def __getattribute__(self, name):
        if name in ("send", "heartbeat", "whoami", "flush_spool", "pending"):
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
        # the original four frames keep their order; `mic` is appended (old clients ignore unknown types)
        self.assertEqual(types, ["state", "link", "spool", "config", "mic"])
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

    def test_delivered_alert_clears_a_stale_offline_badge(self):
        self.assertTrue(wait_for(lambda: self.bridge.link_msg()["status"] == "linked"))
        self.bridge._set_link("offline")
        logging.getLogger("mteas.node").info("backend: %s", "delivered")
        self.assertTrue(wait_for(lambda: self.bridge.link_msg()["status"] == "linked"))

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

    def test_link_check_uses_whoami_only_and_fills_household(self):
        fc = FakeClient()
        seen = {}
        bridge = UiBridge(self.node, client_factory=lambda u, t: seen.update(u=u, t=t) or fc)
        out, reply = collector()
        bridge.handle_message('{"type":"link_check","backend_url":"http://x.test/","device_token":"tok"}', reply)
        self.assertTrue(wait_for(lambda: out))
        self.assertEqual(out[0], {"type": "link_result", "ok": True, "household": "Fake Home", "error": None})
        self.assertEqual(fc.calls, [("whoami",)])           # read-only: never a heartbeat/last_seen write
        out2, reply2 = collector()
        bridge.handle_message('{"type":"link_check","backend_url":"ftp://x","device_token":"tok"}', reply2)
        self.assertFalse(out2[0]["ok"])

    def test_link_check_unsupported_on_old_backend(self):
        fc = FakeClient()
        fc.whoami_result = (False, None, "unsupported", 404)
        bridge = UiBridge(self.node, client_factory=lambda u, t: fc)
        out, reply = collector()
        bridge.handle_message('{"type":"link_check","backend_url":"http://x.test","device_token":"tok"}', reply)
        self.assertTrue(wait_for(lambda: out))
        self.assertEqual(out[0], {"type": "link_result", "ok": False, "household": None, "error": "unsupported"})

    def test_link_follows_node_heartbeat_log(self):
        import logging
        self.assertTrue(wait_for(lambda: self.bridge.link_msg()["status"] == "linked"))   # periodic /me
        self.assertEqual(self.bridge.link_msg()["household"], "Fake Home")
        sunk, sink = collector()
        self.bridge.add_sink(sink)
        logging.getLogger("mteas.node").warning("heartbeat: %s", "unreachable (X)")
        logging.getLogger("mteas.node").info("heartbeat: %s", "ok")
        self.assertEqual([m["status"] for m in sunk if m["type"] == "link"], ["offline", "linked"])
        self.assertEqual(sunk[-1]["household"], "Fake Home")

    def test_an_idle_screen_notices_a_lost_server_quickly(self):
        self.assertLessEqual(UiBridge(make_node(FakeClient())[0]).link_poll_s, 15)

    def test_periodic_link_rejected_and_unsupported(self):
        node, _ = make_node(FakeClient())
        node.client.whoami_result = (False, None, "REJECTED - unknown device token", 401)
        b = UiBridge(node, link_poll_s=3600)
        b.refresh_link()
        self.assertEqual((b.link_msg()["status"], b.link_msg()["household"]), ("offline", None))
        node.client.whoami_result = (False, None, "unsupported", 404)
        b._set_link("linked")
        b.refresh_link()                                     # old backend: keeps the heartbeat-driven status
        self.assertEqual(b.link_msg()["status"], "linked")

    def test_set_config_mic_validated_persisted_and_used_by_calibrate(self):
        cfgfile = os.path.join(self.dir, "cfg.json")
        seen = {}
        bridge = UiBridge(self.node, config_path=cfgfile,
                          ambient_reader=lambda cfg, lvl: seen.update(mic=cfg.mic_device_index) or [100.0] * 5)
        out, reply = collector()
        bridge.handle_message('{"type":"set_config","config":{"mic":"3"}}', reply)
        self.assertEqual(self.node.cfg.mic_device_index, 3)
        self.assertEqual(ConfigStore.load(cfgfile).current.mic_device_index, 3)
        self.assertEqual(bridge.config_msg()["config"]["mic"], "3")
        for bad in ('"x1"', '"-1"', '1.5', 'true', '"99999"', '[]'):
            o2, r2 = collector()
            bridge.handle_message('{"type":"set_config","config":{"mic":%s}}' % bad, r2)
            self.assertEqual(o2[0]["kind"], "error", bad)
            self.assertEqual(self.node.cfg.mic_device_index, 3, bad)
        bridge.handle_message('{"type":"calibrate"}', reply)
        self.assertTrue(wait_for(lambda: seen))
        self.assertEqual(seen["mic"], 3)
        bridge.handle_message('{"type":"set_config","config":{"mic":null}}', reply)   # back to default
        self.assertIsNone(self.node.cfg.mic_device_index)
        self.assertIsNone(bridge.config_msg()["config"]["mic"])

    def _run_flow(self):
        n = self.node
        n.system.inject_keyword("help")
        n.system.inject_claps(2)
        n.system.inject_modifier("fire")

    def test_timeline_events_activation_at_countdown_and_sent_only_for_real_alerts(self):
        sunk, sink = collector()
        self.bridge.add_sink(sink)
        n = self.node
        self._run_flow()
        n.cancel()
        n.drain(5)
        evs = [m for m in sunk if m["type"] == "event"]
        act = [m for m in evs if m["kind"] == "activation"]
        self.assertEqual(len(act), 1)
        self.assertEqual(act[0]["data"]["seconds"], n.cfg.countdown_seconds)
        self.assertTrue(any(m["kind"] == "cancelled" for m in evs))
        self.assertFalse(any(m["kind"] == "sent" for m in evs), "a cancelled record's HTTP 200 is not 'Alert sent'")
        del sunk[:]
        self._run_flow()
        for _ in range(n.cfg.countdown_seconds + 1):
            if n.system.alert.is_active():
                n.system.tick_countdown()
        n.drain(5)
        self.assertTrue(wait_for(lambda: any(m["type"] == "event" and m["kind"] == "sent" for m in sunk)))
        sent = next(m for m in sunk if m["type"] == "event" and m["kind"] == "sent")
        self.assertEqual(sent["data"]["category"], "fire")

    def test_live_clap_count_is_observed_from_listener_status(self):
        sunk, sink = collector()
        self.bridge.add_sink(sink)
        self.node.system.inject_keyword("help")                    # -> collecting_claps
        self.bridge._note_listener_status("1 clap(s) detected - need 2")
        self.bridge._note_listener_status("2 clap(s) detected - need 2")
        self.bridge._note_listener_status("noise")
        counts = [m["claps"] for m in sunk if m["type"] == "state" and m["state"] == "collecting_claps"]
        self.assertEqual(counts[-2:], [1, 2])
        self.bridge._set_state("idle", "Idle")
        before = len(sunk)
        self.bridge._note_listener_status("3 clap(s) detected - need 2")   # ignored outside the clap step
        self.assertEqual(len(sunk), before)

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
            got = [json.loads(ws.recv(timeout=3))["type"] for _ in range(5)]
            self.assertEqual(got, ["state", "link", "spool", "config", "mic"])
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
            for _ in range(5):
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
