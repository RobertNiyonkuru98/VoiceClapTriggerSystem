#!/usr/bin/env python3
"""Post-deploy check used by .github/workflows/deploy.yml (stdlib only).

Waits until the live backend (1) runs the expected commit, if one is given, and
(2) can reach its database, then exits 0. Exits 1 on timeout with the last observation.

  python scripts/wait_for_deploy.py --url https://mteas-backend.onrender.com --commit <sha> --timeout 600

The database probe is a login with deliberately wrong credentials: 401 means the app
queried the users table successfully; 5xx means the database is unreachable.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def get_json(url: str, timeout: float = 30):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def probe_db(base: str, timeout: float = 30) -> int:
    data = urllib.parse.urlencode({"username": "healthcheck", "password": "wrong-on-purpose"}).encode()
    req = urllib.request.Request(f"{base}/api/auth/login", data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def check(base: str, commit: str | None) -> tuple[bool, str]:
    try:
        info = get_json(f"{base}/")
    except Exception as e:  # cold start, connection refused, 502 while redeploying...
        return False, f"unreachable ({type(e).__name__}: {e})"
    if info.get("status") != "running":
        return False, f"unexpected health body: {info}"
    live = info.get("commit")
    if commit and live and not (live.startswith(commit) or commit.startswith(live)):
        return False, f"old version still live (live {live[:7]}, want {commit[:7]})"
    if commit and not live:
        return False, "backend does not report a commit yet (old version still live)"
    code = probe_db(base)
    if code != 401:
        return False, f"database probe returned HTTP {code}, expected 401"
    return True, f"healthy, commit {str(live)[:7]}, database reachable"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--commit", default=None)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--interval", type=int, default=15)
    a = ap.parse_args()
    base = a.url.rstrip("/")
    deadline = time.monotonic() + a.timeout
    while True:
        ok, msg = check(base, a.commit)
        print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)
        if ok:
            return 0
        if time.monotonic() + a.interval > deadline:
            print(f"::error::deploy not healthy after {a.timeout}s: {msg}")
            return 1
        time.sleep(a.interval)


if __name__ == "__main__":
    sys.exit(main())
