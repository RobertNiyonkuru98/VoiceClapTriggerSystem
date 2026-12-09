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

    def test_401_is_not_retried_or_spooled(self):
        Handler.script = [401]
        ok, msg, retryable = self.client.send({"keyword": "x", "outcome": "activated"})
        self.assertFalse(ok)
        self.assertFalse(retryable)
        self.assertIn("REJECTED", msg)
        self.assertEqual(len(Handler.received), 1)
        self.assertEqual(self.client.pending(), 0)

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
