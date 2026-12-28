#!/usr/bin/env python3
"""End-to-end smoke test of the safety loop: real backend + real headless node.

Starts a throwaway PostgreSQL cluster, a local backend and
`python -m pi.node --simulate --no-gpio --ui-port N`, drives the node over its
UI bridge and acts as the responders over REST and the responder WebSocket.
Everything is on 127.0.0.1, in a temp directory that is removed afterwards.
With --database-url it uses that (empty, local) database instead of its own cluster.

    python scripts/safety_loop_smoke.py \
        --backend-python /path/venv/bin/python --device-python /path/venv/bin/python

Needs `websockets` in the interpreter running this script, the PostgreSQL server
binaries (--pg-bin) and `node` (renders the device screen lines). No browser, mic
or speaker: it does not check how anything looks or sounds.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

REPO = Path(__file__).resolve().parents[1]
TOKEN = "dev_kigali_123"                      # demo household seeded outside production
USERS = {"police": ("responder_police", "police123"), "fire": ("responder_fire", "fire123")}
QUESTIONS = ("Is anyone hurt?", "What is happening? Fire, medical, or danger?")
HELP_CLAIM = re.compile(r"on the way|help is coming|help (has|was) |help will", re.I)

# Records what the node would have said (--ui-port gives a real Voice, --simulate alone a silent one).
SPEECH_SHIM = """\
import time
from mteas import voice

def speak(self, text, interrupt=True):
    print(f"SPOKEN\\t{time.time():.3f}\\t{text}", flush=True)

voice.SilentVoice.speak = voice.Voice.speak = speak
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(what: str, fn, timeout: float = 20.0):
    end = time.time() + timeout
    while True:
        value = fn()
        if value:
            return value
        if time.time() > end:
            raise AssertionError(f"timed out waiting for {what}")
        time.sleep(0.1)


class Feed:
    """A websocket whose JSON frames are collected on a background thread."""

    def __init__(self, url: str, first: dict | None = None):
        self.ws = connect(url, open_timeout=5).__enter__()          # closed at process exit
        self.frames: list[dict] = []
        if first:
            self.ws.send(json.dumps(first))
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            for raw in self.ws:
                self.frames.append(json.loads(raw))
        except Exception:
            pass

    def send(self, **msg):
        self.ws.send(json.dumps(msg))

    def mark(self) -> int:
        return len(self.frames)

    def wait(self, what: str, since: int = 0, timeout: float = 20.0, **match) -> dict:
        def find():
            return next((f for f in self.frames[since:]
                         if all(f.get(k) == v for k, v in match.items())), None)
        return wait_for(what, find, timeout)

    def seen(self, since: int = 0, **match) -> list[dict]:
        return [f for f in self.frames[since:] if all(f.get(k) == v for k, v in match.items())]


class Api:
    def __init__(self, base: str):
        self.base = base

    def call(self, method: str, path: str, token: str | None = None, body=None, form=None):
        headers, data = {}, None
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if body is not None:
            headers["Content-Type"], data = "application/json", json.dumps(body).encode()
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or b"null")


class Trial:
    def __init__(self, api: Api, device: Feed, responders: dict, tokens: dict,
                 countdown: int, escalate: int):
        self.api, self.device, self.responders, self.tokens = api, device, responders, tokens
        self.countdown, self.escalate = countdown, escalate
        self.accept_times: list[float] = []

    # ------------------------------------------------------------- helpers
    def events(self, who: str = "police", query: str = "") -> list[dict]:
        return self.api.call("GET", f"/api/events?limit=200{query}", self.tokens[who])

    def event(self, event_id: int) -> dict:
        return next(e for e in self.events() if e["id"] == event_id)

    def set_status(self, who: str, event_id: int, status: str):
        if status == "acknowledged":
            self.accept_times.append(time.time())
        return self.api.call("PATCH", f"/api/events/{event_id}/status", self.tokens[who],
                             body={"status": status})

    def device_status(self, status: str, event_id: int, since: int, timeout: float = 20.0) -> dict:
        return self.device.wait(f"device status {status} for #{event_id}", since, timeout,
                                type="alert", status=status, event_id=event_id)

    def press_help(self, who: str = "police") -> int:
        """HELP -> countdown -> sent; the matching responder sees it. Returns the event id."""
        mark, feed_mark = self.device.mark(), self.responders[who].mark()
        self.device.send(type="button")
        self.device.wait("countdown", mark, type="state", state="countdown")
        sent = self.device.wait("alert sent", mark, type="alert", status="sent")
        event_id = sent["event_id"]
        alert = self.responders[who].wait("responder alert", feed_mark,
                                          type="emergency_alert", id=event_id)
        assert alert["keyword"] == "button" and alert["category"] == "danger", alert
        assert alert["location"]["owner_name"], alert
        return event_id

    def closed_as_false_alarm(self, event_id: int, mark: int):
        self.device_status("false_alarm", event_id, mark)
        assert self.event(event_id)["outcome"] == "false_alarm"

    # ----------------------------------------------------------- scenarios
    def button_sent_escalated_accepted_resolved(self):
        fire_mark, mark = self.responders["fire"].mark(), self.device.mark()
        feed_mark = self.responders["police"].mark()
        event_id = self.press_help()
        for query in ("&category=police", "&category=danger"):
            assert any(e["id"] == event_id for e in self.events(query=query)), query
        self.device_status("escalated", event_id, mark, self.escalate + 15)
        self.responders["police"].wait("responder escalation", feed_mark, self.escalate + 15,
                                       type="escalation", id=event_id)
        assert self.event(event_id)["escalated"] is True
        assert not self.responders["fire"].seen(fire_mark, type="emergency_alert", id=event_id)

        mark = self.device.mark()
        self.set_status("police", event_id, "acknowledged")
        accepted = self.device_status("accepted", event_id, mark)
        assert accepted["unit"] == "Police", accepted
        mark = self.device.mark()
        self.set_status("police", event_id, "resolved")
        self.device_status("resolved", event_id, mark)

    def false_alarm_from_device(self):
        for accept_first in (False, True):
            event_id = self.press_help()
            if accept_first:
                mark = self.device.mark()
                self.set_status("police", event_id, "acknowledged")
                self.device_status("accepted", event_id, mark)
            mark, feed_mark = self.device.mark(), self.responders["police"].mark()
            self.device.send(type="false_alarm")
            self.closed_as_false_alarm(event_id, mark)
            self.responders["police"].wait("responder told", feed_mark, type="status_update",
                                           id=event_id, outcome="false_alarm", source="resident")

    def false_alarm_from_responder(self):
        for accept_first in (False, True):
            event_id = self.press_help()
            if accept_first:
                mark = self.device.mark()
                self.set_status("police", event_id, "acknowledged")
                self.device_status("accepted", event_id, mark)
            mark = self.device.mark()
            self.set_status("police", event_id, "false_alarm")
            self.closed_as_false_alarm(event_id, mark)

    def cancel_sends_nothing(self):
        # only an admin reads cancelled records: no service was alerted to them
        admin = self.api.call("POST", "/api/auth/login",
                              form={"username": "admin", "password": "admin123"})["access_token"]

        def every_event():
            return self.api.call("GET", "/api/events?limit=200", admin)

        before = {e["id"] for e in every_event()}
        mark = self.device.mark()
        marks = {k: f.mark() for k, f in self.responders.items()}
        self.device.send(type="button")
        self.device.wait("countdown", mark, type="state", state="countdown")
        self.device.send(type="cancel")
        self.device.wait("cancelled", mark, type="alert", status="cancelled")
        time.sleep(self.countdown + 2)
        for who, feed in self.responders.items():
            assert not feed.seen(marks[who], type="emergency_alert"), who
        assert not self.device.seen(mark, type="alert", status="sending")
        new = [e for e in every_event() if e["id"] not in before]
        # the node records the cancellation; it must not be an alert
        assert [e["outcome"] for e in new] == ["cancelled"], new

    def button_during_countdown_is_one_alert(self):
        before = {e["id"] for e in self.events()}
        mark, feed_mark = self.device.mark(), self.responders["police"].mark()
        self.device.send(type="button")
        self.device.wait("countdown", mark, type="state", state="countdown")
        self.device.send(type="button")
        time.sleep(1.2)
        self.device.send(type="button")
        event_id = self.device.wait("alert sent", mark, type="alert", status="sent")["event_id"]
        time.sleep(self.countdown + 2)
        assert len([e for e in self.events() if e["id"] not in before]) == 1
        assert len(self.responders["police"].seen(feed_mark, type="emergency_alert")) == 1
        self.set_status("police", event_id, "false_alarm")     # tidy up
        self.device_status("false_alarm", event_id, mark)

    def voice_simulated_alert(self):
        for how in ("inject", "simulate"):
            mark, feed_mark = self.device.mark(), self.responders["fire"].mark()
            police_mark = self.responders["police"].mark()
            if how == "inject":
                self.device.send(type="inject_keyword", phrase="help me")
                self.device.wait("claps window", mark, type="state", state="collecting_claps")
                self.device.send(type="inject_claps", count=self.required_claps)
                self.device.wait("modifier window", mark, type="state", state="waiting_modifier")
                self.device.send(type="inject_modifier", phrase="fire")
            else:
                self.device.send(type="simulate")
            event_id = self.device.wait("alert sent", mark, type="alert", status="sent")["event_id"]
            alert = self.responders["fire"].wait("fire alert", feed_mark,
                                                 type="emergency_alert", id=event_id)
            assert alert["category"] == "fire" and alert["keyword"] != "button", alert
            assert not self.responders["police"].seen(police_mark, type="emergency_alert")
            self.set_status("fire", event_id, "acknowledged")
            assert self.device_status("accepted", event_id, mark)["unit"] == "Fire"
            self.set_status("fire", event_id, "resolved")
            self.device_status("resolved", event_id, mark)

    # -------------------------------------------------------- conversation
    def question(self, q, event_id: int, since: int, timeout: float = 30.0):
        return self.device.wait(f"question {q} for #{event_id}", since, timeout,
                                type="question", q=q, event_id=event_id)

    def accept_unannounced(self, who: str, event_id: int):
        """Accept where the device must not speak about it (not counted by honest_wording)."""
        self.api.call("PATCH", f"/api/events/{event_id}/status", self.tokens[who],
                      body={"status": "acknowledged"})

    def answers_reach_responders_and_add_fire(self):
        mark, police, fire = (self.device.mark(), self.responders["police"].mark(),
                              self.responders["fire"].mark())
        event_id = self.press_help()
        self.question("hurt", event_id, mark)
        self.device.send(type="answer", q="hurt", answer="yes")
        self.responders["police"].wait("hurt: yes", police, type="answers", id=event_id, answer_hurt="yes")
        assert not self.responders["fire"].seen(fire, id=event_id)
        self.question("situation", event_id, mark)
        self.device.send(type="answer", q="situation", answer="fire")
        alert = self.responders["fire"].wait("fire alerted", fire, type="emergency_alert", id=event_id)
        assert alert["also_category"] == "fire" and alert["category"] == "danger", alert
        self.responders["police"].wait("says fire", police, type="answers", id=event_id,
                                       answer_situation="fire")
        self.set_status("fire", event_id, "acknowledged")
        assert self.device_status("accepted", event_id, mark)["unit"] == "Fire"
        assert self.event(event_id)["outcome"] == "activated", "police must still have it"
        self.accept_unannounced("police", event_id)
        wait_for("police acceptance", lambda: self.event(event_id)["outcome"] == "acknowledged")
        self.set_status("police", event_id, "resolved")
        self.device_status("resolved", event_id, mark)

    def unanswered_questions_give_up(self):
        mark, police = self.device.mark(), self.responders["police"].mark()
        before = len(self.spoken())
        event_id = self.press_help()
        for field in ("answer_hurt", "answer_situation"):
            self.responders["police"].wait(f"{field}: no answer", police, 60, type="answers",
                                           id=event_id, **{field: "no_answer"})
        self.device.wait("questions cleared", mark, type="question", q=None)
        asked = [line for _, line in self.spoken()[before:] if line in QUESTIONS]
        # once and one repeat each; an escalation line in between makes it ask once more
        for q in QUESTIONS:
            assert 2 <= asked.count(q) <= 3, asked
        self.set_status("police", event_id, "false_alarm")
        self.device_status("false_alarm", event_id, mark)

    def quiet_mode_is_screen_only(self):
        mark, police = self.device.mark(), self.responders["police"].mark()
        self.device.send(type="button")
        self.device.wait("countdown", mark, type="state", state="countdown")
        self.device.send(type="quiet", on=True)
        self.device.wait("quiet on", mark, type="quiet", on=True)
        time.sleep(0.3)
        before = len(self.spoken())
        event_id = self.device.wait("alert sent", mark, type="alert", status="sent")["event_id"]
        self.question("hurt", event_id, mark)
        self.device.send(type="answer", q="hurt", answer="no")
        self.responders["police"].wait("hurt: no", police, type="answers", id=event_id, answer_hurt="no")
        self.accept_unannounced("police", event_id)
        self.device_status("accepted", event_id, mark)
        self.set_status("police", event_id, "resolved")
        self.device_status("resolved", event_id, mark)
        self.device.wait("quiet over", mark, type="quiet", on=False)
        assert self.spoken()[before:] == [], self.spoken()[before:]

    # ------------------------------------------------------------- honesty
    def honest_wording(self, spoken: list[tuple[float, str]]):
        claims = [t for t, line in spoken if HELP_CLAIM.search(line)]
        assert len(claims) == len(self.accept_times), (
            f"{len(claims)} spoken help claims for {len(self.accept_times)} acceptances")
        # claim number n cannot come before the n-th acceptance was requested
        for said, asked in zip(claims, self.accept_times):
            assert said >= asked - 0.01, "help claimed before acceptance"

        frames = list(self.device.frames)
        alerts = [f for f in frames if f.get("type") == "alert"]
        script = ("import {alertText} from %s;"
                  "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>"
                  "console.log(JSON.stringify(JSON.parse(s).map(a=>alertText(a)?.line??null))))"
                  % json.dumps((REPO / "device/src/lib/alertText.js").as_uri()))
        lines = json.loads(subprocess.run(
            ["node", "--input-type=module", "-e", script], input=json.dumps(alerts),
            capture_output=True, text=True, check=True, timeout=30).stdout)
        for frame, line in zip(alerts, lines):
            assert line, f"no screen line for {frame}"
            assert bool(HELP_CLAIM.search(line)) == (frame["status"] == "accepted"), (frame, line)
        for f in frames:
            text = f.get("message") or f.get("text") or ""
            assert not HELP_CLAIM.search(text), f


def run(trial: Trial, spoken_lines) -> int:
    failed = 0
    steps = [
        ("button: countdown, sent, police sees it, escalation, accept, resolve",
         trial.button_sent_escalated_accepted_resolved),
        ("false alarm from the device (before and after acceptance)", trial.false_alarm_from_device),
        ("false alarm from the responder (before and after acceptance)",
         trial.false_alarm_from_responder),
        ("cancel sends no alert", trial.cancel_sends_nothing),
        ("button during a countdown gives one alert", trial.button_during_countdown_is_one_alert),
        ("voice-simulated alerts still work", trial.voice_simulated_alert),
        ("answers reach responders; a fire answer adds fire, police keeps it",
         trial.answers_reach_responders_and_add_fire),
        ("unanswered questions: one repeat, then 'no answer'", trial.unanswered_questions_give_up),
        ("quiet mode: screen only, answers still work", trial.quiet_mode_is_screen_only),
        ("spoken and screen text never claim help before acceptance",
         lambda: trial.honest_wording(spoken_lines())),
    ]
    for name, step in steps:
        try:
            step()
            print(f"PASS  {name}", flush=True)
        except Exception as exc:
            failed += 1
            print(f"FAIL  {name}: {type(exc).__name__}: {exc}", flush=True)
    return failed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--backend-python", default=sys.executable)
    ap.add_argument("--device-python", default=sys.executable)
    ap.add_argument("--pg-bin", default="/usr/lib/postgresql/16/bin")
    ap.add_argument("--database-url", help="empty local database to use instead of starting PostgreSQL")
    ap.add_argument("--escalate", type=int, default=6, help="MTEAS_ESCALATE_SECONDS")
    ap.add_argument("--countdown", type=int, default=3)
    args = ap.parse_args()
    if args.database_url and urllib.parse.urlsplit(args.database_url).hostname not in ("localhost", "127.0.0.1"):
        ap.error("--database-url must point at this machine")

    tmp = Path(tempfile.mkdtemp(prefix="mteas-smoke-"))
    pg_bin, pg_data = Path(args.pg_bin), tmp / "pg"
    pg_port, api_port, ui_port = free_port(), free_port(), free_port()
    procs: list[subprocess.Popen] = []
    logs = []
    pg_started = False

    def start(name: str, cmd: list, cwd: Path, env: dict):
        out = open(tmp / f"{name}.log", "w")
        logs.append(out)
        procs.append(subprocess.Popen(cmd, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT))

    # Only local settings reach the children: nothing inherited can point elsewhere.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("MTEAS_") and k not in ("DATABASE_URL", "ENV", "PYTHONPATH")}
    env.update(PYTHON_DOTENV_DISABLED="1", PYTHONUNBUFFERED="1")
    try:
        database_url = args.database_url
        if not database_url:
            subprocess.run([pg_bin / "initdb", "-D", pg_data, "-U", "postgres", "-A", "trust"],
                           check=True, capture_output=True)
            subprocess.run([pg_bin / "pg_ctl", "-D", pg_data, "-l", tmp / "pg.log", "-w", "-o",
                            f"-p {pg_port} -k {tmp} -c listen_addresses=127.0.0.1 -c shared_buffers=16MB",
                            "start"], check=True, capture_output=True)
            pg_started = True
            subprocess.run([pg_bin / "createdb", "-h", "127.0.0.1", "-p", str(pg_port), "-U", "postgres",
                            "mteas"], check=True, capture_output=True)
            database_url = f"postgresql+asyncpg://postgres@127.0.0.1:{pg_port}/mteas"

        base = f"http://127.0.0.1:{api_port}"
        start("backend", [args.backend_python, "-m", "uvicorn", "backend.main:app",
                          "--host", "127.0.0.1", "--port", str(api_port)], REPO,
              {**env, "ENV": "development", "MTEAS_ESCALATE_SECONDS": str(args.escalate),
               "DATABASE_URL": database_url})
        api = Api(base)

        def up():
            try:
                return api.call("POST", "/api/auth/login",
                                form={"username": USERS["police"][0], "password": USERS["police"][1]})
            except OSError:
                return None
        wait_for("backend", up, 90)
        tokens = {k: api.call("POST", "/api/auth/login",
                              form={"username": u, "password": p})["access_token"]
                  for k, (u, p) in USERS.items()}

        (tmp / "shim").mkdir()
        (tmp / "shim" / "sitecustomize.py").write_text(SPEECH_SHIM)
        start("node", [args.device_python, "-m", "pi.node", "--simulate", "--no-gpio",
                       "--ui-port", str(ui_port), "--countdown", str(args.countdown),
                       "--backend-url", base, "--device-token", TOKEN], tmp,
              {**env, "PYTHONPATH": f"{tmp / 'shim'}{os.pathsep}{REPO}"})

        def bridge():
            try:
                return Feed(f"ws://127.0.0.1:{ui_port}/ws")
            except OSError:
                return None
        device = wait_for("UI bridge", bridge, 30)

        responders = {}
        for who, token in tokens.items():
            responders[who] = Feed(f"ws://127.0.0.1:{api_port}/ws/responder",
                                   {"type": "auth", "token": token})
            responders[who].wait("auth_ok", type="auth_ok")

        trial = Trial(api, device, responders, tokens, args.countdown, args.escalate)
        trial.required_claps = device.wait("config", type="config")["config"]["required_claps"]

        def spoken():
            rows = (line.split("\t", 2) for line in (tmp / "node.log").read_text().splitlines()
                    if line.startswith("SPOKEN\t"))
            out = [(float(t), text) for _, t, text in rows]
            assert out, "no spoken lines were captured"
            return out

        trial.spoken = spoken
        failed = run(trial, spoken)
        if failed:
            for name in ("backend", "node"):
                print(f"--- {name}.log (tail)\n" + (tmp / f"{name}.log").read_text()[-3000:])
        print(f"{'FAILED' if failed else 'OK'}: {failed} scenario(s) failed")
        return 1 if failed else 0
    finally:
        for p in reversed(procs):
            p.terminate()
        for p in reversed(procs):
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
        if pg_started:
            subprocess.run([pg_bin / "pg_ctl", "-D", pg_data, "-m", "fast", "-w", "stop"],
                           capture_output=True)
        for f in logs:
            f.close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
