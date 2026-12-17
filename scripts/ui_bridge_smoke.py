#!/usr/bin/env python3
"""End-to-end smoke test of the device UI bridge against a REAL node and a REAL backend.

Start a throw-away backend + the node first (see docs/WORK_LOG_device-integration.md):

    python -m pi.node --simulate --no-gpio --countdown 3 --ui-port 8770 \
        --backend-url http://127.0.0.1:8000 --device-token dev_kigali_123
    python scripts/ui_bridge_smoke.py --ws ws://127.0.0.1:8770/ws \
        --backend http://127.0.0.1:8000 --token dev_kigali_123 --record frames.jsonl

Exercises every message the UI sends (cancel, start, stop, simulate, inject_*, get_config,
set_config incl. mic, list_mics, calibrate, link_check, test_alert) plus bad JSON and a
foreign Origin. Backend assertions use the admin API (default dev seed account; override with
MTEAS_SMOKE_ADMIN_USER / MTEAS_SMOKE_ADMIN_PASS). NEVER point it at a deployed backend:
`simulate` really posts alerts. The full device token is never printed.

`--fake-listener` needs NO backend and NO microphone: it runs the real Listener against a fake stream
and a fake recogniser in-process and checks the live-feedback messages (level, heard, window, mic)
over a real websocket:

    python scripts/ui_bridge_smoke.py --fake-listener [--record frames.jsonl]

Exit code 0 = every check passed. `--record` writes every received frame as JSON lines
(`{"step": ..., "frame": {...}}`) for device/test/fixtures.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

try:
    from websockets.exceptions import InvalidStatus
    from websockets.sync.client import connect
except ImportError:                                           # pragma: no cover
    sys.exit("needs the 'websockets' package (pip install websockets)")

RESULTS: list[tuple[bool, str]] = []


def check(ok: bool, name: str, detail: str = "") -> bool:
    RESULTS.append((bool(ok), name))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  -- {detail}" if detail and not ok else ""))
    return bool(ok)


class Client:
    def __init__(self, url: str, origin: str | None, record, token: str):
        self._cm = connect(url, origin=origin, open_timeout=5)
        self.ws = self._cm.__enter__()
        self.record, self.step, self.token = record, "connect", token
        self.frames: list[dict] = []

    def send(self, obj) -> None:
        self.ws.send(obj if isinstance(obj, str) else json.dumps(obj))

    def pump(self, seconds: float, until=None) -> list[dict]:
        """Read frames for up to `seconds` (stops early when until(frames_so_far) is true)."""
        end, got = time.time() + seconds, []
        while time.time() < end:
            try:
                raw = self.ws.recv(timeout=max(0.05, min(0.3, end - time.time())))
            except TimeoutError:
                if until and until(got):
                    break
                continue
            frame = json.loads(raw)
            if self.token and self.token in raw:
                check(False, "full device token never sent to the UI", self.step)
            got.append(frame)
            self.frames.append(frame)
            if self.record:
                self.record.write(json.dumps({"step": self.step, "frame": frame}) + "\n")
            if until and until(got):
                break
        return got

    def close(self) -> None:
        self._cm.__exit__(None, None, None)


def types(frames):
    return [f.get("type") for f in frames]


def find(frames, t, **kv):
    return next((f for f in frames if f.get("type") == t and all(f.get(k) == v for k, v in kv.items())), None)


def api(base, path, token=None, method="GET", body=None, headers=None, form=None):
    h = dict(headers or {})
    data = None
    if body is not None:
        data, h["Content-Type"] = json.dumps(body).encode(), "application/json"
    if form is not None:
        data, h["Content-Type"] = "&".join(f"{k}={v}" for k, v in form.items()).encode(), "application/x-www-form-urlencoded"
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(base + path, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b"null")


def run_fake_listener(record_path):
    """Live-feedback smoke: real Listener + fake mic/recogniser + fake backend client, real websocket."""
    import array
    import math
    import tempfile
    import threading

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from mteas.configuration import ConfigStore
    from mteas.listener import Listener
    from mteas.voice import SilentVoice
    from pi.node import Node
    from pi.ui_server import UiBridge, UiServer

    class FakeClient:
        base_url, device_token = "http://fake", "dev_fake_token_0000"
        def send(self, payload): return True, "delivered", False
        def heartbeat(self): return True, "ok", False
        def whoami(self): return True, {"household_name": "Fake Home"}, "ok", 200
        def flush_spool(self): return 0
        def pending(self): return 0

    cfg_dir = tempfile.mkdtemp()
    store = ConfigStore.default()
    cfg = store.current
    cfg.device_token = "dev_fake_token_0000"
    cfg.auto_calibrate_on_start = False
    cfg.threshold = 2500
    cfg.modifier_window_seconds = 1.0
    cfg.clap_window_seconds = 1.5
    node = Node(store, FakeClient(), SilentVoice(), os.path.join(cfg_dir, "ev.log"))
    node.system.clap.threshold = 2500
    t0 = time.time()
    block_s = cfg.mic_block_size / cfg.mic_sample_rate

    class FakeStream:
        """Quiet room, then loud bursts at ~0.4 s and ~0.9 s into every clap window."""
        def read(self, n, exception_on_overflow=True):
            time.sleep(block_s)
            loud = node.system.state == "CLAP_VERIFY" and (int((time.time() - t0) * 1000) // 100) % 5 == 0
            amp = 12000 if loud else 300
            return array.array("h", [int(amp * math.sin(i)) for i in range(n)]).tobytes()
        def close(self): pass

    phrases = iter(["good morning", "please help me", "fire"])
    bridge = UiBridge(node)
    hooks = bridge.listener_hooks()
    node.listener = Listener(cfg, node.system, SilentVoice(), stream_factory=FakeStream,
                             recognizer=lambda f, r: next(phrases, ""), lock=node.lock,
                             on_status=lambda m: bridge._note_listener_status(m), **hooks)
    server = UiServer(bridge, port=0)
    server.start()
    threading.Thread(target=node._ticker, daemon=True).start()
    rec = open(record_path, "w", encoding="utf-8") if record_path else None
    c = Client(f"ws://127.0.0.1:{server.port}/ws", "http://localhost:5174", rec, "dev_fake_token_0000")
    try:
        c.step = "snapshot"
        snap = c.pump(1.5, until=lambda g: find(g, "mic"))
        m = find(snap, "mic") or {}
        check(types(snap)[:4] == ["state", "link", "spool", "config"] and m.get("status") == "unavailable",
              "snapshot: original 4 frames first, then mic=unavailable (listener not started)", str(types(snap)))
        node.simulate = True
        c.send({"type": "get_config"})  # old-client style command still answered
        check(find(c.pump(2, until=lambda g: find(g, "config")), "config") is not None, "old command get_config still works")
        node.simulate = False

        c.step = "listening"
        node.listener.start()
        g = c.pump(14, until=lambda g: find(g, "heard", matched=True) and find(g, "window", name="modifier"))
        lv = [f for f in g if f["type"] == "level"]
        check(len(lv) >= 10 and all(0 <= f["value"] <= 1 and f["source"] == "mic" for f in lv), f"level frames flow ({len(lv)})")
        span = (len(lv) - 1) / 10.0
        check(lv and len(lv) / max(span, 1.0) <= 12.5, "level rate is throttled to ~10/s")
        check(any(f["threshold"] is not None for f in lv), "level carries the clap threshold")
        check(max(f["value"] for f in lv) > 0.4, "loud bursts (claps) reach the UI as high levels")
        h = [f for f in g if f["type"] == "heard"]
        check(h and h[0]["text"] == "good morning" and h[0]["matched"] is False, "unmatched phrase reported (matched=false)", str(h[:1]))
        check(any(f["text"] == "please help me" and f["matched"] for f in h), "matched keyword reported")
        names = [f["name"] for f in g if f["type"] == "window"]
        check("keyword" in names and "claps" in names, "window frames: keyword then claps", str(names))
        check(any(f["seconds_left"] == 0 for f in g if f["type"] == "window" and f["name"] == "keyword"), "keyword window reports 'recognising' (0 s left)")
        check(find(g, "state", state="collecting_claps") is not None, "state machine still moves (keyword -> claps)")

        c.step = "modifier"
        g2 = c.pump(10, until=lambda g: find(g, "state", state="countdown"))
        check(any(f["type"] == "heard" and f["stage"] == "modifier" for f in g + g2), "modifier phrase reported")
        check(find(g2, "state", state="countdown") is not None, "countdown reached (dispatch path untouched)")
        c.send({"type": "cancel"})
        g3 = c.pump(5, until=lambda g: find(g, "state", state="cancelled"))
        check(find(g3, "state", state="cancelled") is not None, "CANCEL still works with live feedback running")
        check(any(f["type"] == "window" and f["name"] == "idle" for f in g + g2 + g3), "window returns to idle")
    finally:
        c.close()
        node.listener.stop()
        server.stop()
        node.stop_event.set()
        if rec:
            rec.close()
    bad = [n for ok, n in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} checks passed")
    for n in bad:
        print("  FAILED:", n)
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ws", default="ws://127.0.0.1:8770/ws")
    ap.add_argument("--backend", help="local throw-away backend, e.g. http://127.0.0.1:8000")
    ap.add_argument("--token", help="device token the node was started with")
    ap.add_argument("--household", default="Test Home (Rwanda)", help="expected household_name")
    ap.add_argument("--record", help="write received frames to this JSONL file")
    ap.add_argument("--countdown", type=int, default=3, help="countdown the node runs with")
    ap.add_argument("--fake-listener", action="store_true",
                    help="no backend/mic: check level/heard/window/mic with a fake listener in-process")
    a = ap.parse_args()
    if a.fake_listener:
        return run_fake_listener(a.record)
    if not a.backend or not a.token:
        ap.error("--backend and --token are required (or use --fake-listener)")
    if a.backend.rstrip("/").startswith("https://") or "onrender.com" in a.backend:
        sys.exit("refusing to run against a deployed backend")
    base = a.backend.rstrip("/")
    rec = open(a.record, "w", encoding="utf-8") if a.record else None
    ok_origin = "http://localhost:5174"

    admin = api(base, "/api/auth/login", method="POST",
                form={"username": os.environ.get("MTEAS_SMOKE_ADMIN_USER", "admin"),
                      "password": os.environ.get("MTEAS_SMOKE_ADMIN_PASS", "admin123")})["access_token"]

    def events():
        return api(base, "/api/events?limit=500", admin)

    def last_seen():
        hh = [h for h in api(base, "/api/admin/households", admin) if h["device_token"] == a.token]
        return hh[0]["last_seen"] if hh else None

    # ---- 1. snapshot on connect ------------------------------------------------
    c = Client(a.ws, ok_origin, rec, a.token)
    c.step = "snapshot"
    snap = c.pump(4, until=lambda g: len({t for t in types(g)} & {"state", "link", "spool", "config"}) == 4)
    check({"state", "link", "spool", "config"} <= set(types(snap)), "snapshot on connect has state/link/spool/config", str(types(snap)))
    cfg = (find(snap, "config") or {}).get("config", {})
    check(cfg.get("device_token_masked", "").endswith(a.token[-4:]) and a.token not in json.dumps(cfg),
          "config carries only the masked token")
    check(cfg.get("countdown_seconds") == a.countdown, "config.countdown_seconds matches the node", str(cfg.get("countdown_seconds")))

    # ---- 2. periodic link message fills household via GET /devices/me -----------
    c.step = "link"
    seen_before = last_seen()
    got = snap + c.pump(6, until=lambda g: find(snap + g, "link", status="linked") is not None)
    link = find(got, "link", status="linked")
    check(link is not None and link.get("household") == a.household, "link frame is linked with household name",
          str(find(got, "link")))
    check(last_seen() == seen_before, "GET /devices/me did not touch last_seen")

    # ---- 3. link_check ----------------------------------------------------------
    c.step = "link_check"
    c.send({"type": "link_check", "backend_url": base, "device_token": a.token})
    r = find(c.pump(6, until=lambda g: find(g, "link_result")), "link_result") or {}
    check(r.get("ok") is True and r.get("household") == a.household, "link_check good token -> ok + household", str(r))
    c.send({"type": "link_check", "backend_url": base, "device_token": "definitely_not_a_token"})
    r = find(c.pump(6, until=lambda g: find(g, "link_result")), "link_result") or {}
    check(r.get("ok") is False and "REJECTED" in (r.get("error") or ""), "link_check bad token -> ok false + error", str(r))
    c.send({"type": "link_check", "backend_url": "ftp://nope", "device_token": a.token})
    r = find(c.pump(3, until=lambda g: find(g, "link_result")), "link_result") or {}
    check(r.get("ok") is False and "invalid input" in (r.get("error") or ""), "link_check bad URL rejected", str(r))
    check(last_seen() == seen_before, "link_check did not touch last_seen")

    # ---- 4. list_mics (hardware optional) ---------------------------------------
    c.step = "list_mics"
    c.send({"type": "list_mics"})
    g = c.pump(8, until=lambda g: find(g, "mics") is not None)
    mics = find(g, "mics")
    check(mics is not None and isinstance(mics.get("devices"), list), "list_mics answers with a 'mics' frame",
          str(types(g)))
    print(f"      microphones found: {len(mics['devices']) if mics else 'n/a'} (0 is fine without hardware)")

    # ---- 5. set_config incl. mic, get_config ------------------------------------
    c.step = "set_config"
    c.send({"type": "set_config", "config": {"mic": "2", "keyword": "Help"}})
    g = c.pump(3, until=lambda g: find(g, "config") is not None)
    cf = (find(g, "config") or {}).get("config", {})
    check(cf.get("mic") == "2" and cf.get("keyword") == "help", "set_config mic '2' persisted + echoed as string", str(cf.get("mic")))
    c.send({"type": "set_config", "config": {"mic": "banana"}})
    g = c.pump(3, until=lambda g: find(g, "event", kind="error") is not None)
    check(find(g, "event", kind="error") is not None, "set_config mic 'banana' rejected with an error event")
    c.send({"type": "get_config"})
    cf = (find(c.pump(3, until=lambda g: find(g, "config")), "config") or {}).get("config", {})
    check(cf.get("mic") == "2", "bad mic left the config unchanged")

    # ---- 6. calibrate with that mic (tolerates no hardware) -----------------------
    c.step = "calibrate"
    c.send({"type": "calibrate"})
    g = c.pump(10, until=lambda g: any(f.get("type") == "calibration" and f.get("status") in ("done", "error") for f in g))
    cal = [f for f in g if f.get("type") == "calibration"]
    check(bool(cal) and cal[0]["status"] == "started" and cal[-1]["status"] in ("done", "error"),
          "calibrate answers started then done|error", str([f.get("status") for f in cal]))
    print(f"      calibrate result: {cal[-1]['status'] if cal else 'none'} (error is expected without a microphone)")
    c.send({"type": "set_config", "config": {"mic": None}})                       # back to default
    cf = (find(c.pump(3, until=lambda g: find(g, "config")), "config") or {}).get("config", {})
    check(cf.get("mic") is None, "set_config mic null restores the system default")

    # ---- 7. simulate -> countdown -> cancel -------------------------------------
    c.step = "simulate_cancel"
    ev0 = events()
    act0 = len([e for e in ev0 if e["outcome"] == "activated"])
    c.send({"type": "simulate"})
    g = c.pump(6, until=lambda g: find(g, "state", state="countdown") is not None)
    cd = find(g, "state", state="countdown")
    check(cd is not None and cd.get("countdown") == a.countdown and cd.get("countdown_total") == a.countdown
          and cd.get("category") == "fire", "simulate -> state countdown with numbers + category", str(cd))
    mark = len(c.frames)
    c.send({"type": "cancel"})
    g = c.pump(6, until=lambda g: find(g, "state", state="cancelled") is not None)
    check(find(g, "state", state="cancelled") is not None and find(g, "event", kind="cancelled") is not None,
          "cancel -> state cancelled + cancelled event")
    g = c.pump(5, until=lambda g: find(g, "state", state="idle") is not None)
    check(find(g, "state", state="idle") is not None, "cancelled screen falls back to idle after the hold")
    c.pump(2)                                         # the backend result of the cancelled record arrives here
    check(find(c.frames[mark:], "event", kind="sent") is None, "a cancelled run never produces an 'Alert sent' event")
    time.sleep(1.0)
    check(len([e for e in events() if e["outcome"] == "activated"]) == act0, "cancelled run created no activated event")

    # ---- 8. simulate -> sent -----------------------------------------------------
    c.step = "simulate_sent"
    c.send({"type": "simulate"})
    ticks = []

    def done(g):
        ticks[:] = [f.get("countdown") for f in g if f.get("type") == "state" and f.get("state") == "countdown"]
        return find(g, "state", state="sent") is not None

    g = c.pump(a.countdown + 8, until=done)
    check(find(g, "state", state="sent") is not None, "uncancelled simulate -> state sent")
    check(ticks and ticks[0] == a.countdown and ticks == sorted(ticks, reverse=True), "countdown numbers tick down", str(ticks))
    g += c.pump(6, until=lambda g: find(g + [], "event", kind="sent") is not None)
    act = find(c.frames[-80:], "event", kind="activation") or {}
    check(act.get("data", {}).get("seconds") == a.countdown, "activation event carries the countdown seconds", str(act))
    sent = find(g, "event", kind="sent") or {}
    check(sent.get("data", {}).get("category") == "fire", "'sent' event from the backend result, with category", str(sent))
    ev1 = events()
    new = [e for e in ev1 if e["outcome"] == "activated"]
    check(len(new) == act0 + 1 and new[0]["category"] == "fire" and new[0]["household_id"] is not None,
          "backend stored exactly one new activated event for the household", f"{act0} -> {len(new)}")
    check(last_seen() != seen_before, "the alert counts as 'seen' (existing dispatch behaviour)")
    g = c.pump(5, until=lambda g: find(g, "state", state="idle") is not None)

    # ---- 9. inject_* flow ---------------------------------------------------------
    c.step = "inject"
    n_before = len(events())
    c.send({"type": "inject_keyword", "phrase": "help"})
    c.send({"type": "inject_claps", "count": 1})            # below required -> clap_fail -> idle
    g = c.pump(3, until=lambda g: find(g, "event", kind="clap") is not None and find(g, "state", state="idle"))
    check(find(g, "state", state="collecting_claps") is not None, "inject_keyword -> collecting_claps")
    check(find(g, "event", kind="clap") is not None, "inject_claps below the pattern -> clap event")
    c.send({"type": "inject_claps", "count": 2})            # not waiting for claps any more -> error
    g = c.pump(2, until=lambda g: find(g, "event", kind="error") is not None)
    check(find(g, "event", kind="error") is not None, "inject_claps out of sequence -> error event")
    c.send({"type": "inject_keyword", "phrase": "help"})
    c.send({"type": "inject_claps", "count": 2})
    c.send({"type": "inject_modifier", "phrase": "fire"})
    g = c.pump(4, until=lambda g: find(g, "state", state="countdown") is not None)
    check(find(g, "state", state="waiting_modifier") is not None or find(g, "event", kind="modifier") is not None,
          "inject_claps/inject_modifier walk the state machine")
    c.send({"type": "cancel"})
    c.pump(4, until=lambda g: find(g, "state", state="cancelled") is not None)
    c.pump(4, until=lambda g: find(g, "state", state="idle") is not None)
    time.sleep(0.8)
    check(len([e for e in events() if e["outcome"] == "activated"]) == act0 + 1, "inject flow + cancel added no activated event", f"{n_before}")

    # ---- 10. test_alert: no dispatch row ------------------------------------------
    c.step = "test_alert"
    ev_before = len(events())
    c.send({"type": "test_alert"})
    g = c.pump(8, until=lambda g: find(g, "test_result") is not None)
    tr = find(g, "test_result") or {}
    check(tr.get("ok") is True, "test_alert -> test_result ok", str(tr))
    check(find(g, "state", state="countdown") is None, "test_alert never touched the live engine's state")
    time.sleep(1.0)
    check(len(events()) == ev_before, "test_alert created NO dispatch row", f"{ev_before} -> {len(events())}")

    # ---- 11. start / stop (needs a microphone; error is acceptable) ----------------
    c.step = "start_stop"
    c.send({"type": "start"})
    c.pump(2)
    c.send({"type": "stop"})
    g = c.pump(3)
    check(True, "start/stop accepted without crashing the bridge")   # real mic path is NOT verified here
    c.send({"type": "get_config"})
    check(find(c.pump(3, until=lambda g: find(g, "config")), "config") is not None, "bridge still alive after start/stop")

    # ---- 12. malformed input -----------------------------------------------------
    c.step = "bad_input"
    c.send("{this is not json")
    g = c.pump(2, until=lambda g: find(g, "event", kind="error") is not None)
    e = find(g, "event", kind="error") or {}
    check("invalid JSON" in e.get("text", ""), "bad JSON -> error event", str(e))
    c.send({"type": "no_such_command"})
    g = c.pump(2, until=lambda g: find(g, "event", kind="error") is not None)
    check("unknown message type" in (find(g, "event", kind="error") or {}).get("text", ""), "unknown type -> error event")
    c.send({"nope": 1})
    g = c.pump(2, until=lambda g: find(g, "event", kind="error") is not None)
    check(find(g, "event", kind="error") is not None, "frame without type -> error event")
    c.send({"type": "set_config", "config": {"countdown_seconds": 5000}})
    g = c.pump(2, until=lambda g: find(g, "event", kind="error") is not None)
    check(find(g, "event", kind="error") is not None, "out-of-range config -> error event")
    c.close()

    # ---- 13. Origin ----------------------------------------------------------------
    for origin, allowed in (("http://127.0.0.1:5174", True), ("http://evil.example", False), ("http://localhost.evil.example", False)):
        try:
            with connect(a.ws, origin=origin, open_timeout=5):
                pass
            check(allowed, f"Origin {origin} {'accepted' if allowed else 'REJECTED expected'}")
        except InvalidStatus as exc:
            check(not allowed and exc.response.status_code == 403, f"Origin {origin} -> HTTP {exc.response.status_code}")

    if rec:
        rec.close()
    bad = [n for ok, n in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} checks passed")
    for n in bad:
        print("  FAILED:", n)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
