"""BackendClient tests against a local fake HTTP server (stdlib only)."""
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from mteas.backend_client import BackendClient


class Handler(BaseHTTPRequestHandler):
    script = []          # list of status codes to answer, in order
    received = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Handler.received.append(body)
        code = Handler.script.pop(0) if Handler.script else 200
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"id": len(Handler.received)}).encode())

    get_script = []      # (code, body dict) for GET /api/devices/me
    get_headers = []

    def do_GET(self):
        Handler.get_headers.append(self.headers.get("X-Device-Token"))
        code, body = Handler.get_script.pop(0) if Handler.get_script else (200, {"household_name": "H"})
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *a):
        pass


class BackendClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Handler)
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        Handler.script, Handler.received = [], []
        self.spool = tempfile.mktemp(suffix=".jsonl")
        self.client = BackendClient(self.url, "dev_abc", spool_path=self.spool,
                                    retries=3, backoff_s=0, sleep=lambda s: None)

    def tearDown(self):
        if os.path.exists(self.spool):
            os.remove(self.spool)

    def test_success_sends_token_and_timestamp(self):
        ok, msg, _ = self.client.send({"keyword": "jesus", "outcome": "activated"})
        self.assertTrue(ok)
        self.assertIn("delivered", msg)
        self.assertEqual(Handler.received[0]["device_id"], "dev_abc")
        self.assertIn("timestamp", Handler.received[0])

    def test_retry_and_spool_replay_reuse_the_same_event_id(self):
        Handler.script = [503, 503, 503, 503, 503, 503]
        self.client.send({"keyword": "jesus", "outcome": "activated"})
        spooled = [json.loads(l) for l in open(self.spool) if l.strip()]
        self.assertEqual(len(spooled), 1)
        self.assertTrue(spooled[0]["client_event_id"])
        Handler.script = []
        self.client.flush_spool()
        self.assertEqual(Handler.received[-1]["client_event_id"], spooled[0]["client_event_id"])

    def test_two_different_alerts_get_different_ids(self):
        self.client.send({"keyword": "a", "outcome": "activated"})
        self.client.send({"keyword": "b", "outcome": "activated"})
        ids = {r["client_event_id"] for r in Handler.received[-2:]}
        self.assertEqual(len(ids), 2)

    def test_401_is_not_retried_but_activated_alert_is_spooled(self):
        Handler.script = [401]
        ok, msg, retryable = self.client.send({"keyword": "x", "outcome": "activated"})
        self.assertFalse(ok)
        self.assertFalse(retryable)
        self.assertIn("REJECTED", msg)
        self.assertEqual(len(Handler.received), 1)
        self.assertEqual(self.client.pending(), 1)

    def test_401_cancelled_and_422_activated_are_not_spooled(self):
        Handler.script = [401, 422]
        self.client.send({"keyword": "x", "outcome": "cancelled"})
        self.client.send({"keyword": "x", "outcome": "activated"})
        self.assertEqual(self.client.pending(), 0)

    def _write_spool(self, *lines):
        with open(self.spool, "w", encoding="utf-8") as f:
            f.write("".join(lines))

    def test_corrupt_line_is_quarantined_and_good_ones_still_sent(self):
        good = json.dumps({"keyword": "x", "outcome": "activated", "device_id": "dev_abc"})
        self._write_spool(good + "\n", '{"keyword": "tor', "\n", good + "\n")
        self.assertEqual(self.client.flush_spool(), 2)   # must not raise
        self.assertEqual(self.client.pending(), 0)
        with open(self.spool + ".corrupt", encoding="utf-8") as f:
            self.assertIn('{"keyword": "tor', f.read())
        os.remove(self.spool + ".corrupt")

    def test_pending_survives_corrupt_line(self):
        self._write_spool("garbage\n")
        self.assertEqual(self.client.pending(), 0)
        os.remove(self.spool + ".corrupt")

    def test_spool_rewrite_is_atomic_via_replace(self):
        import unittest.mock as m
        self.client._spool({"outcome": "activated", "n": 1})
        with m.patch("mteas.backend_client.os.replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                self.client._spool({"outcome": "activated", "n": 2})
        # the failed rewrite left the previous spool intact (not truncated)
        self.assertEqual(self.client.pending(), 1)
        if os.path.exists(self.spool + ".tmp"):
            os.remove(self.spool + ".tmp")

    def test_flush_keeps_401_403_404_429_5xx(self):
        for code in (401, 403, 404, 429, 500):
            self.client._spool({"outcome": "activated", "code": code})
        Handler.script = [401, 403, 404, 429, 500]
        self.assertEqual(self.client.flush_spool(), 0)
        self.assertEqual(self.client.pending(), 5)

    def test_flush_drops_400_and_422_only(self):
        for n in range(3):
            self.client._spool({"outcome": "activated", "n": n})
        Handler.script = [422, 400, 503]
        self.assertEqual(self.client.flush_spool(), 0)
        self.assertEqual(self.client.pending(), 1)

    def test_spool_is_capped_dropping_oldest(self):
        c = BackendClient(self.url, "dev_abc", spool_path=self.spool, spool_max=3,
                          retries=1, sleep=lambda s: None)
        for n in range(5):
            c._spool({"outcome": "activated", "n": n})
        with open(self.spool, encoding="utf-8") as f:
            self.assertEqual([json.loads(l)["n"] for l in f], [2, 3, 4])

    def test_alert_spooled_during_flush_is_kept(self):
        self.client._spool({"outcome": "activated", "n": 0})
        orig = self.client._post_raw

        def slow(p):
            if p.get("n") == 0:          # while "on the network", a new alert arrives
                self.client._spool({"outcome": "activated", "n": 1})
            return orig(p)
        self.client._post_raw = slow
        self.assertEqual(self.client.flush_spool(), 1)
        with open(self.spool, encoding="utf-8") as f:
            self.assertEqual([json.loads(l)["n"] for l in f], [1])

    def test_5xx_retries_then_succeeds(self):
        Handler.script = [503, 503, 200]
        ok, _, _ = self.client.send({"keyword": "x", "outcome": "activated"})
        self.assertTrue(ok)
        self.assertEqual(len(Handler.received), 3)

    def test_persistent_failure_spools_activated_alert_and_flush_resends(self):
        Handler.script = [500, 500, 500]
        ok, msg, _ = self.client.send({"keyword": "x", "outcome": "activated"})
        self.assertFalse(ok)
        self.assertIn("saved offline", msg)
        self.assertEqual(self.client.pending(), 1)
        self.assertEqual(self.client.flush_spool(), 1)
        self.assertEqual(self.client.pending(), 0)
        self.assertEqual(Handler.received[-1]["timestamp"], Handler.received[0]["timestamp"])

    def test_heartbeat_ok_and_rejected(self):
        ok, _, _ = self.client.heartbeat()
        self.assertTrue(ok)
        self.assertEqual(Handler.received[-1], {"device_id": "dev_abc"})
        Handler.script = [401]
        ok, msg, retryable = self.client.heartbeat()
        self.assertFalse(ok)
        self.assertFalse(retryable)
        self.assertIn("REJECTED", msg)

    def test_whoami_ok_unsupported_and_rejected(self):
        Handler.get_script, Handler.get_headers = [], []
        ok, info, msg, code = self.client.whoami()
        self.assertTrue(ok)
        self.assertEqual((info["household_name"], code), ("H", 200))
        self.assertEqual(Handler.get_headers, ["dev_abc"])
        self.assertEqual(Handler.received, [])               # no POST: nothing written server side
        Handler.get_script = [(404, {"detail": "Not Found"})]
        self.assertEqual(self.client.whoami(), (False, None, "unsupported", 404))
        Handler.get_script = [(401, {"detail": "x"})]
        ok, info, msg, code = self.client.whoami()
        self.assertEqual((ok, info, code), (False, None, 401))
        self.assertIn("REJECTED", msg)
        down = BackendClient("http://127.0.0.1:9", "t", timeout_s=1)
        self.assertFalse(down.whoami()[0])

    def test_cancelled_events_are_not_spooled(self):
        Handler.script = [500, 500, 500]
        self.client.send({"keyword": "x", "outcome": "cancelled"})
        self.assertEqual(self.client.pending(), 0)

    def test_unreachable_server(self):
        c = BackendClient("http://127.0.0.1:9", "t", spool_path=self.spool, retries=2,
                          backoff_s=0, timeout_s=1, sleep=lambda s: None)
        ok, msg, _ = c.send({"keyword": "x", "outcome": "activated"})
        self.assertFalse(ok)
        self.assertIn("unreachable", msg)
        self.assertEqual(c.pending(), 1)


if __name__ == "__main__":
    unittest.main()
