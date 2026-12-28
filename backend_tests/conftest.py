import os

# Keep the background escalation task from pushing extra WebSocket messages into
# unrelated tests on a slow machine. Escalation tests lower it themselves.
os.environ.setdefault("MTEAS_ESCALATE_SECONDS", "3600")
