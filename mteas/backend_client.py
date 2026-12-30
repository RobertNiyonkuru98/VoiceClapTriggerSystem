"""Qt-free HTTP client for POST /api/dispatch with retries and an offline spool.

A safety device must not lose an alert because WiFi blinked. Policy:
  * network error / HTTP 5xx / 429  -> retry with backoff, then spool to disk
  * HTTP 400/422 (payload invalid)  -> do NOT retry or spool (it will never work)
  * HTTP 401/403/404 on an `activated` alert -> spooled (the token may be fixed
    or the household re-registered later; a real emergency is never discarded)
  * spooled alerts are re-sent by `flush_spool()` (the node calls it periodically);
    only 400/422 are dropped there. The spool is capped (oldest dropped, logged),
    rewritten atomically, and unparsable lines go to `<spool>.corrupt`.
Only stdlib is used, so it runs anywhere (Pi, CI).
"""
from __future__ import annotations

import json
import logging
import os
import uuid
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Callable, Optional, Tuple

# (ok, message, retryable)
Result = Tuple[bool, str, bool]

log = logging.getLogger("mteas.backend_client")

SPOOL_MAX_ENTRIES = 200
# Statuses meaning "this payload can never be accepted": safe to drop.
_PERMANENT_REJECT = (400, 422)


class BackendClient:
    def __init__(self, base_url: str, device_token: str, spool_path: Optional[str] = None,
                 retries: int = 3, backoff_s: float = 1.0, timeout_s: float = 10.0,
                 sleep: Callable[[float], None] = time.sleep,
                 spool_max: int = SPOOL_MAX_ENTRIES):
        self.base_url = base_url.rstrip("/")
        self.device_token = device_token
        self.spool_path = spool_path
        self.retries = retries
        self.backoff_s = backoff_s
        self.timeout_s = timeout_s
        self._sleep = sleep
        self.spool_max = spool_max
        self._spool_lock = threading.Lock()
        self._flush_lock = threading.Lock()
        # Optional observers; they never change what is sent, retried or spooled.
        #   on_delivered(payload, event_id|None)   on_rejected(payload)  (dropped from the spool)
        self.on_delivered: Optional[Callable[[dict, Optional[int]], None]] = None
        self.on_rejected: Optional[Callable[[dict], None]] = None
        # live listening: (event_id) -> may the server offer "Listen" for it?
        self.listen_allowed: Optional[Callable[[int], bool]] = None
        # what the heartbeat says about the power supply, and the household's people
        self.power_state: Optional[Callable[[], Optional[str]]] = None
        self.on_people: Optional[Callable[[list], None]] = None
        self.cut = False                # demo only: behave as if the internet were gone

    def _open(self, req):
        if self.cut:
            raise urllib.error.URLError("simulated: no internet")
        return urllib.request.urlopen(req, timeout=self.timeout_s)

    def _notify(self, hook, *args) -> None:
        if hook:
            try:
                hook(*args)
            except Exception:
                log.exception("delivery observer failed")

    # ---------------------------------------------------------------- send
    def _post_once(self, payload: dict) -> Result:
        return self._post_raw(payload)[:3]

    def _post_raw(self, payload: dict) -> Tuple[bool, str, bool, Optional[int]]:
        """(ok, message, retryable, http_status or None)."""
        body = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"{self.base_url}/api/dispatch", data=body, method="POST",
            headers={"Content-Type": "application/json"})
        try:
            with self._open(req) as r:
                data = json.loads(r.read() or b"{}")
                result = True, f"delivered (event #{data.get('id', '?')})", False, 200
                eid = data.get("id")
                self._notify(self.on_delivered, payload, eid if isinstance(eid, int) else None)
                return result
        except urllib.error.HTTPError as e:
            if e.code == 401:
                return False, "REJECTED - unknown device token", False, 401
            retryable = e.code >= 500 or e.code == 429
            return False, f"HTTP {e.code}", retryable, e.code
        except Exception as e:  # DNS, refused, timeout...
            return False, f"unreachable ({type(e).__name__})", True, None

    def send(self, payload: dict) -> Result:
        """Deliver `payload` (device_id is filled in). Spools on retryable failure."""
        payload = {**payload, "device_id": self.device_token or "local"}
        # Stamp the time of the alert itself, so a re-sent spooled alert is not mistaken for a new one.
        payload.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
        # Idempotency key: a retry or a spool replay of this alert carries the same id,
        # so the server can recognise it and not raise a second emergency.
        payload.setdefault("client_event_id", uuid.uuid4().hex)
        result: Result = (False, "not attempted", True)
        for attempt in range(self.retries):
            ok, msg, retryable, code = self._post_raw(payload)
            result = (ok, msg, retryable)
            if ok:
                return result
            if not retryable:
                # 401 (and friends) may be fixed later: keep a real emergency.
                # 400/422 can never succeed: do not spool.
                if code not in _PERMANENT_REJECT and payload.get("outcome") == "activated":
                    self._spool(payload)
                    msg += " - saved offline, will retry"
                return False, msg, False
            if attempt < self.retries - 1:
                self._sleep(self.backoff_s * (2 ** attempt))
        ok, msg, _ = result
        if payload.get("outcome") == "activated":   # never drop a real alert
            self._spool(payload)
            msg += " - saved offline, will retry"
        return False, msg, True

    def heartbeat(self) -> Result:
        """Tell the backend this device is alive (shown as Online in the admin console)."""
        body = {"device_id": self.device_token}
        power = self.power_state() if self.power_state else None
        if power:
            body["power"] = power
        req = urllib.request.Request(
            f"{self.base_url}/api/devices/heartbeat", method="POST",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"})
        try:
            with self._open(req):
                return True, "ok", False
        except urllib.error.HTTPError as e:
            if e.code == 401:
                return False, "REJECTED - unknown device token", False
            return False, f"HTTP {e.code}", True
        except Exception as e:
            return False, f"unreachable ({type(e).__name__})", True

    def whoami(self) -> Tuple[bool, Optional[dict], str, Optional[int]]:
        """Read-only GET /api/devices/me -> (ok, info|None, message, http_status|None).

        Never writes last_seen. A 404 means an older backend without the route:
        message is 'unsupported'. Not used by the send/retry/spool paths.
        """
        req = urllib.request.Request(
            f"{self.base_url}/api/devices/me", method="GET",
            headers={"X-Device-Token": self.device_token})
        try:
            with self._open(req) as r:
                data = json.loads(r.read() or b"{}")
                return True, data if isinstance(data, dict) else {}, "ok", 200
        except urllib.error.HTTPError as e:
            if e.code == 401:
                return False, None, "REJECTED - unknown device token", 401
            if e.code == 404:
                return False, None, "unsupported", 404
            return False, None, f"HTTP {e.code}", e.code
        except Exception as e:
            return False, None, f"unreachable ({type(e).__name__})", None

    # -------------------------------------------------------- alert status
    def alert_status(self, event_id: int) -> Optional[dict]:
        """GET /api/devices/alerts/{id}; None on any error (incl. 404 on an older backend)."""
        req = urllib.request.Request(
            f"{self.base_url}/api/devices/alerts/{int(event_id)}", method="GET",
            headers={"X-Device-Token": self.device_token})
        try:
            if self.listen_allowed and self.listen_allowed(int(event_id)):
                req.add_header("X-Listen-Allowed", "1")
            with self._open(req) as r:
                data = json.loads(r.read() or b"{}")
                return data if isinstance(data, dict) else None
        except Exception:
            return None

    def false_alarm(self, event_id: int) -> bool:
        """POST .../false-alarm; True only if the server confirms it (409/404/offline = False)."""
        req = urllib.request.Request(
            f"{self.base_url}/api/devices/alerts/{int(event_id)}/false-alarm", method="POST",
            data=b"", headers={"X-Device-Token": self.device_token})
        try:
            with self._open(req) as r:
                data = json.loads(r.read() or b"{}")
                return isinstance(data, dict) and data.get("status") == "false_alarm"
        except Exception:
            return False

    def send_answer(self, event_id: int, question: str, answer: str) -> Tuple[bool, bool]:
        """POST .../answers -> (stored, worth retrying). Never spooled: the alert is what matters."""
        req = urllib.request.Request(
            f"{self.base_url}/api/devices/alerts/{int(event_id)}/answers", method="POST",
            data=json.dumps({"question": question, "answer": answer}).encode(),
            headers={"X-Device-Token": self.device_token, "Content-Type": "application/json"})
        try:
            with self._open(req):
                return True, False
        except urllib.error.HTTPError as e:
            return False, e.code >= 500 or e.code == 429
        except Exception:
            return False, True

    # ----------------------------------------------- people around the home
    def household_people(self, method: str = "GET", path: str = "",
                         body: Optional[dict] = None) -> Tuple[Optional[dict], Optional[str]]:
        """/api/devices/people... -> (the household's list, None) or (None, why not).
        Never spooled: a choice about who is told must not be applied later by surprise."""
        req = urllib.request.Request(
            f"{self.base_url}/api/devices/people{path}", method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"X-Device-Token": self.device_token, "Content-Type": "application/json"})
        try:
            with self._open(req) as r:
                data = json.loads(r.read())
                if isinstance(data, dict) and isinstance(data.get("people"), list):
                    self._notify(self.on_people, data["people"])
                return data, None
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read())["detail"]
                if isinstance(detail, list):          # validation errors
                    detail = detail[0]["msg"].removeprefix("Value error, ")
            except Exception:
                detail = f"HTTP {e.code}"
            return None, str(detail)
        except Exception:
            return None, "Cannot reach the server. Nothing was changed."

    # --------------------------------------------------------------- spool
    def _read_spool_locked(self) -> list:
        """Parse the spool; unparsable lines are quarantined, never raised."""
        items, bad = [], []
        if not self.spool_path or not os.path.exists(self.spool_path):
            return items
        with open(self.spool_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                    if not isinstance(obj, dict):
                        raise ValueError("not an object")
                    items.append(obj)
                except ValueError:
                    bad.append(line if line.endswith("\n") else line + "\n")
        if bad:
            log.error("spool: %d unparsable line(s) moved to %s.corrupt", len(bad), self.spool_path)
            try:
                with open(self.spool_path + ".corrupt", "a", encoding="utf-8") as f:
                    f.writelines(bad)
            except OSError as exc:
                log.error("spool: cannot write .corrupt file: %s", exc)
            self._write_spool_locked(items)      # drop them from the live spool
        return items

    def _write_spool_locked(self, items: list) -> None:
        """Atomic rewrite: temp file + fsync + os.replace (a crash keeps the old file)."""
        if len(items) > self.spool_max:
            log.error("spool full (%d): dropping %d oldest alert(s)", self.spool_max,
                      len(items) - self.spool_max)
            items = items[-self.spool_max:]
        tmp = self.spool_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for p in items:
                f.write(json.dumps(p) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.spool_path)

    def _spool(self, payload: dict) -> None:
        if not self.spool_path:
            return
        with self._spool_lock:
            self._write_spool_locked(self._read_spool_locked() + [payload])

    def pending(self) -> int:
        if not self.spool_path or not os.path.exists(self.spool_path):
            return 0
        with self._spool_lock:
            return len(self._read_spool_locked())

    def flush_spool(self) -> int:
        """Try to re-send spooled alerts once each; returns how many were delivered.

        Network calls happen outside the lock so a fresh alert is never blocked.
        Only 400/422 are dropped; everything else (5xx, 429, 401/403/404, network)
        stays for the next attempt.
        """
        if not self.spool_path or not os.path.exists(self.spool_path):
            return 0
        if not self._flush_lock.acquire(blocking=False):
            return 0                                  # another flush is running
        try:
            with self._spool_lock:
                snapshot = self._read_spool_locked()
            sent, done = 0, []                        # done: delivered or permanently rejected
            for p in snapshot:
                ok, _msg, _retryable, code = self._post_raw(p)
                if ok:
                    sent += 1
                    done.append(p)
                elif code in _PERMANENT_REJECT:
                    log.error("spool: dropping alert rejected with HTTP %s", code)
                    self._notify(self.on_rejected, p)
                    done.append(p)
            if done:
                with self._spool_lock:
                    current = self._read_spool_locked()   # includes anything spooled meanwhile
                    for p in done:
                        if p in current:
                            current.remove(p)
                    self._write_spool_locked(current)
            return sent
        finally:
            self._flush_lock.release()
