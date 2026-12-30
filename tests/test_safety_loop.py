"""Safety loop: HELP button, honest lines, status follow-up, bridge frames.
Fakes only (the one server is a loopback fake of the backend contract)."""
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from mteas import messages
from mteas.backend_client import BackendClient
from mteas.configuration import ConfigStore
from mteas.followup import AlertFollower
from pi.node import Node
from pi.ui_server import UiBridge
from tests.test_listener import make as make_listener

TOKEN = "dev_0123456789abcdef"


def wait_for(fn, timeout=10.0):     # returns as soon as fn() is true: room for a busy machine
    end = time.time() + timeout
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.01)
    return False


class RecordingVoice:
    def __init__(self):
        self.lines = []

    def speak(self, text, interrupt=True):
        self.lines.append(text)

    def wait(self, timeout=15.0):
        pass


class FakeClient:
    base_url = "http://fake"
    device_token = TOKEN

    def __init__(self, result=(True, "delivered (event #7)", False), event_id=7):
        self.result, self.event_id = result, event_id
        self.sent, self.status, self.false_ok = [], None, True
        self.on_delivered = self.on_rejected = None

    def send(self, payload):
        self.sent.append(payload)
        if self.result[0] and self.on_delivered:
            self.on_delivered(payload, self.event_id)
        return self.result

    def alert_status(self, event_id):
        return self.status

    def false_alarm(self, event_id):
        return self.false_ok

    def pending(self):
        return 0


def make_node(client=None):
    store = ConfigStore.default()
    store.current.device_token = TOKEN
    store.current.countdown_seconds = 3
    voice = RecordingVoice()
    node = Node(store, client or FakeClient(), voice, tempfile.mktemp(suffix=".log"))
    node.follower.poll_s = 0.01
    return node, voice


def expire(node):
    while node.system.alert.is_active():
        node.system.tick_countdown()
    node.drain()


class ButtonTests(unittest.TestCase):
    def test_button_uses_the_countdown_and_dispatch_path(self):
        node, voice = make_node()
        node.button()
        self.assertEqual(node.system.state, "COUNTDOWN")
        self.assertEqual(node.client.sent, [])                 # nothing before expiry
        expire(node)
        p = node.client.sent[0]
        self.assertEqual((p["keyword"], p["clap_count"], p["category"], p["outcome"]),
                         ("button", 0, "danger", "activated"))
        self.assertTrue(p["client_event_id"])

    def test_second_press_during_countdown_changes_nothing(self):
        node, _ = make_node()
        node.button()
        node.system.tick_countdown()
        node.button()
        self.assertEqual(node.system.alert.remaining, 2)
        expire(node)
        self.assertEqual(len(node.client.sent), 1)

    def test_cancel_says_nothing_was_sent(self):
        node, voice = make_node()
        node.button()
        node.cancel()
        node.drain()
        self.assertEqual(node.client.sent[0]["outcome"], "cancelled")
        self.assertEqual(node.client.sent[0]["keyword"], "button")
        self.assertEqual(voice.lines[-1], messages.CANCELLED)
        self.assertIsNone(node.follower.snapshot())

    def test_voice_alert_keeps_the_configured_keyword(self):
        node, _ = make_node()
        node.button()
        node.cancel()
        node.system.inject_keyword("please help me")
        node.system.inject_claps(2)
        node.system.inject_modifier("fire")
        expire(node)
        self.assertEqual(node.client.sent[-1]["keyword"], node.cfg.keyword)


class HonestSpeechTests(unittest.TestCase):
    def press(self, client):
        node, voice = make_node(client)
        node.button()
        expire(node)
        return node, [l for l in voice.lines if not l.isdigit() and not l.startswith("Emergency alert in")]

    def test_delivered_never_claims_help(self):
        node, lines = self.press(FakeClient())
        self.assertEqual(lines, [messages.SENDING, messages.DELIVERED])
        self.assertFalse(any("on the way" in l for l in lines))
        node.stop_event.set()

    def test_offline_is_queued_then_delivered_later(self):
        client = FakeClient((False, "unreachable - saved offline, will retry", True))
        node, lines = self.press(client)
        self.assertEqual(lines, [messages.SENDING, messages.QUEUED])
        client.on_delivered(client.sent[0], 9)                  # spool replay
        frame = node.follower.snapshot()
        self.assertEqual(frame.pop("backup")["status"], "no_contacts")   # none set on this device
        self.assertEqual(frame, {"type": "alert", "status": "sent", "event_id": 9, "unit": None})
        node.stop_event.set()

    def test_permanent_reject_does_not_claim_it_is_saved(self):
        node, lines = self.press(FakeClient((False, "HTTP 422", False)))
        self.assertEqual(lines, [messages.SENDING, messages.FAILED])
        self.assertIsNone(node.follower.snapshot())


class FollowUpTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.lines, self.frames = [], []
        self.f = AlertFollower(self.client, lambda t, interrupt=True: self.lines.append(t), poll_s=0.01)
        self.f.on_change(self.frames.append)
        self.addCleanup(self.f.stop_event.set)

    def deliver(self):
        self.f.begin("k")
        self.f.delivered("k", 7)

    def statuses(self):
        return [m["status"] for m in self.frames]

    def test_escalated_once_then_accepted_then_resolved(self):
        self.deliver()
        self.client.status = {"id": 7, "status": "sent", "escalated": True}
        self.assertTrue(wait_for(lambda: "escalated" in self.statuses()))
        time.sleep(0.05)
        self.client.status = {"id": 7, "status": "accepted", "responder_unit": "fire", "escalated": True}
        self.assertTrue(wait_for(lambda: "accepted" in self.statuses()))
        time.sleep(0.05)
        self.client.status = {"id": 7, "status": "resolved"}
        self.assertTrue(wait_for(lambda: "resolved" in self.statuses()))
        self.assertEqual(self.statuses(), ["sending", "sent", "escalated", "accepted", "resolved"])
        self.assertEqual(self.lines, [messages.SENDING, messages.DELIVERED, messages.ESCALATED,
                                      "A fire responder accepted. Help is on the way.", messages.RESOLVED])
        self.assertIsNone(self.f.snapshot())

    def test_errors_and_old_backend_stay_waiting(self):
        self.client.alert_status = lambda i: (_ for _ in ()).throw(OSError())
        self.deliver()
        time.sleep(0.05)
        self.assertEqual(self.statuses(), ["sending", "sent"])

    def test_following_stops_after_the_time_limit(self):
        now = [0.0]
        self.f.clock = lambda: now[0]
        self.deliver()
        now[0] = 901
        time.sleep(0.05)
        self.client.status = {"id": 7, "status": "accepted"}
        time.sleep(0.05)
        self.assertNotIn("accepted", self.statuses())
        self.assertIsNone(self.f.snapshot())

    def test_cancelling_a_second_countdown_says_the_first_is_still_open(self):
        self.deliver()
        self.f.cancelled()
        self.assertTrue(self.frames[-1]["earlier_open"])
        self.assertEqual(self.lines[-1], messages.CANCELLED_EARLIER_OPEN)

    def test_false_alarm_success_and_refusal(self):
        self.assertFalse(self.f.false_alarm())                  # nothing delivered
        self.deliver()
        self.client.false_ok = False
        self.assertTrue(self.f.false_alarm())
        self.assertTrue(wait_for(lambda: messages.FALSE_ALARM_FAILED in self.lines))
        self.assertEqual(self.f.snapshot()["status"], "sent")
        self.assertTrue(wait_for(lambda: self.frames[-1].get("false_alarm_failed")))
        self.client.false_ok = True
        self.assertTrue(self.f.false_alarm())
        self.assertTrue(wait_for(lambda: self.statuses()[-1] == "false_alarm"))
        self.assertEqual(self.lines[-1], messages.FALSE_ALARM)

    def test_false_alarm_by_someone_else_says_to_press_help(self):
        self.deliver()
        self.client.status = {"id": 7, "status": "false_alarm"}
        self.assertTrue(wait_for(lambda: "false_alarm" in self.statuses()))
        self.assertEqual(self.lines[-1], messages.FALSE_ALARM_BY_OTHERS)
        self.assertIn("press HELP", self.lines[-1])
        self.assertTrue(self.frames[-1]["by_others"])

    def test_own_false_alarm_seen_by_a_poll_first_is_not_blamed_on_others(self):
        release = threading.Event()
        self.client.false_alarm = lambda i: release.wait(3) or True
        self.addCleanup(release.set)
        self.deliver()
        self.assertTrue(self.f.false_alarm())
        self.client.status = {"id": 7, "status": "false_alarm"}   # server committed, reply not back yet
        self.assertTrue(wait_for(lambda: "false_alarm" in self.statuses()))
        self.assertEqual(self.lines[-1], messages.FALSE_ALARM)
        self.assertNotIn("by_others", self.frames[-1])

    def test_alert_spooled_before_a_restart_is_followed_on_delivery(self):
        self.f.delivered("old", 3)
        self.assertEqual(self.f.snapshot()["event_id"], 3)


class Backend(BaseHTTPRequestHandler):
    seen = []
    down = False

    def log_message(self, *a):
        pass

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.seen.append((self.path, self.headers.get("X-Device-Token")))
        if self.path.endswith("/404"):
            return self.reply(404, {})
        self.reply(200, {"id": 5, "status": "sent"})

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.seen.append((self.path, self.headers.get("X-Device-Token")))
        if self.down:
            return self.reply(503, {})
        if self.path.endswith("/9/false-alarm"):
            return self.reply(409, {})
        if self.path.endswith("/false-alarm"):
            return self.reply(200, {"id": 5, "status": "false_alarm"})
        self.reply(200, {"id": 5})


class ClientContractTests(unittest.TestCase):
    def setUp(self):
        Backend.seen, Backend.down = [], False
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = BackendClient(f"http://127.0.0.1:{srv.server_port}", TOKEN,
                                    spool_path=os.path.join(tmp.name, "s.jsonl"), sleep=lambda s: None)
        self.delivered = []
        self.client.on_delivered = lambda p, i: self.delivered.append((p["client_event_id"], i))

    def test_status_and_false_alarm(self):
        self.assertEqual(self.client.alert_status(5)["status"], "sent")
        self.assertIsNone(self.client.alert_status(404))
        self.assertTrue(self.client.false_alarm(5))
        self.assertFalse(self.client.false_alarm(9))
        self.assertTrue(all(t == TOKEN for _, t in Backend.seen))
        self.assertEqual(Backend.seen[2][0], "/api/devices/alerts/5/false-alarm")

    def test_id_is_reported_on_direct_and_spooled_delivery(self):
        self.client.send({"outcome": "activated", "client_event_id": "a"})
        Backend.down = True
        self.client.send({"outcome": "activated", "client_event_id": "b"})
        Backend.down = False
        self.assertEqual(self.client.flush_spool(), 1)
        self.assertEqual(self.delivered, [("a", 5), ("b", 5)])

    def test_a_broken_observer_does_not_break_delivery(self):
        self.client.on_delivered = lambda p, i: 1 / 0
        with self.assertLogs("mteas.backend_client", "ERROR"):
            self.assertTrue(self.client.send({"outcome": "activated"})[0])
        self.assertEqual(self.client.pending(), 0)


class OwnVoiceTests(unittest.TestCase):
    def test_a_window_the_device_spoke_into_is_dropped(self):
        listener, system, stream, _ = make_listener()

        class Speaking:
            generation = 0
            busy = False

            def speak(self, *a, **k):
                pass

            def wait(self, *a):
                pass

        voice = listener.voice = Speaking()
        read = stream.read

        def talking(n, exception_on_overflow=True):
            voice.generation += 1          # an announcement starts mid-window
            return read(n, exception_on_overflow)

        stream.read = talking
        listener.run_cycle(stream)
        self.assertEqual(system.state, "IDLE")

    def test_waits_while_the_device_is_speaking(self):
        listener, system, stream, _ = make_listener(phrases=("nothing",))
        waited = []

        class Busy:
            busy = True

            def speak(self, *a, **k):
                pass

            def wait(self, *a):
                waited.append(1)

        listener.voice = Busy()
        listener.run_cycle(stream)
        self.assertEqual(waited, [1])


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.node, _ = make_node()
        self.node.follower.poll_s = 60
        self.addCleanup(self.node.stop_event.set)
        self.bridge = UiBridge(self.node)
        self.bridge.start()
        self.addCleanup(self.bridge.close)
        self.out = []
        self.bridge.add_sink(self.out.append)

    def cmd(self, t):
        self.bridge.handle_message(json.dumps({"type": t}), self.out.append)

    def alerts(self):
        return [m for m in self.out if m["type"] == "alert"]

    def test_button_alert_and_false_alarm(self):
        self.cmd("button")
        self.cmd("button")
        self.assertEqual(sum(m["type"] == "state" and m["state"] == "countdown" and m["countdown"] == 3
                             for m in self.out), 1)             # one countdown, not restarted
        self.assertFalse(any(m["type"] == "alert" for m in self.bridge.snapshot()))
        expire(self.node)
        self.assertEqual([m["status"] for m in self.alerts()], ["sending", "sent"])
        self.assertEqual(self.bridge.snapshot()[-1], {"type": "alert", "status": "sent", "event_id": 7, "unit": None})
        self.cmd("false_alarm")
        self.assertTrue(wait_for(lambda: self.alerts()[-1]["status"] == "false_alarm"))
        self.assertFalse(any(m["type"] == "alert" for m in self.bridge.snapshot()))
        self.assertNotIn("Alert sent", [m.get("message") for m in self.out if m["type"] == "state"])

    def test_false_alarm_with_nothing_delivered_is_an_error(self):
        self.cmd("false_alarm")
        self.assertEqual(self.out[-1]["kind"], "error")


if __name__ == "__main__":
    unittest.main()
