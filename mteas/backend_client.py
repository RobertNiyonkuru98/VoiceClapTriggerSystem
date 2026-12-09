"""Qt-free HTTP client for POST /api/dispatch with retries and an offline spool.

A safety device must not lose an alert because WiFi blinked. Policy:
  * network error / HTTP 5xx / 429  -> retry with backoff, then spool to disk
  * HTTP 4xx (e.g. 401 bad token)   -> do NOT retry or spool (it will never work)
  * spooled alerts are re-sent by `flush_spool()` (the node calls it periodically)
Only stdlib is used, so it runs anywhere (Pi, CI).
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Callable, Optional, Tuple

# (ok, message, retryable)
Result = Tuple[bool, str, bool]


class BackendClient:
    def __init__(self, base_url: str, device_token: str, spool_path: Optional[str] = None,
                 retries: int = 3, backoff_s: float = 1.0, timeout_s: float = 10.0,
                 sleep: Callable[[float], None] = time.sleep):
        self.base_url = base_url.rstrip("/")
        self.device_token = device_token
        self.spool_path = spool_path
        self.retries = retries
        self.backoff_s = backoff_s
        self.timeout_s = timeout_s
        self._sleep = sleep
        self._spool_lock = threading.Lock()

    # ---------------------------------------------------------------- send
    def _post_once(self, payload: dict) -> Result:
        body = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"{self.base_url}/api/dispatch", data=body, method="POST",
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                data = json.loads(r.read() or b"{}")
                return True, f"delivered (event #{data.get('id', '?')})", False
        except urllib.error.HTTPError as e:
            if e.code == 401:
                return False, "REJECTED - unknown device token", False
            retryable = e.code >= 500 or e.code == 429
            return False, f"HTTP {e.code}", retryable
        except Exception as e:  # DNS, refused, timeout...
            return False, f"unreachable ({type(e).__name__})", True

    def send(self, payload: dict) -> Result:
        """Deliver `payload` (device_id is filled in). Spools on retryable failure."""
        payload = {**payload, "device_id": self.device_token or "local"}
        # Stamp the time of the alert itself, so a re-sent spooled alert is not mistaken for a new one.
        payload.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
        result: Result = (False, "not attempted", True)
        for attempt in range(self.retries):
            result = self._post_once(payload)
            if result[0] or not result[2]:
                return result
            if attempt < self.retries - 1:
                self._sleep(self.backoff_s * (2 ** attempt))
        ok, msg, _ = result
        if payload.get("outcome") == "activated":   # never drop a real alert
            self._spool(payload)
            msg += " - saved offline, will retry"
        return False, msg, True

    def heartbeat(self) -> Result:
        """Tell the backend this device is alive (shown as Online in the admin console)."""
        req = urllib.request.Request(
            f"{self.base_url}/api/devices/heartbeat", method="POST",
            data=json.dumps({"device_id": self.device_token}).encode(),
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s):
                return True, "ok", False
        except urllib.error.HTTPError as e:
            if e.code == 401:
                return False, "REJECTED - unknown device token", False
            return False, f"HTTP {e.code}", True
        except Exception as e:
            return False, f"unreachable ({type(e).__name__})", True

    # --------------------------------------------------------------- spool
    def _spool(self, payload: dict) -> None:
        if not self.spool_path:
            return
        with self._spool_lock, open(self.spool_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(payload) + "\n")

    def pending(self) -> int:
        if not self.spool_path or not os.path.exists(self.spool_path):
            return 0
        with self._spool_lock, open(self.spool_path, encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())

    def flush_spool(self) -> int:
        """Try to re-send spooled alerts once each; returns how many were delivered."""
        if not self.spool_path or not os.path.exists(self.spool_path):
            return 0
        with self._spool_lock:
            with open(self.spool_path, encoding="utf-8") as f:
                items = [json.loads(line) for line in f if line.strip()]
            keep, sent = [], 0
            for p in items:
                ok, _msg, retryable = self._post_once(p)
                if ok:
                    sent += 1
                elif retryable:
                    keep.append(p)
                # non-retryable (4xx): drop, it can never be delivered
            with open(self.spool_path, "w", encoding="utf-8") as f:
                for p in keep:
                    f.write(json.dumps(p) + "\n")
        return sent
