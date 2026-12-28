"""Every line the device says about an alert, in one place (easy to translate).

Honesty rule: never say help is coming before a responder has ACCEPTED the alert.
The device screen has its own copy of these lines in device/src/lib/alertText.js.
"""
from __future__ import annotations

from typing import Optional

SENDING = "Sending your alert."
DELIVERED = "Your alert was received. Waiting for a responder."
ESCALATED = "No answer yet. We are still trying."
QUEUED = ("No connection. Your alert is saved and we keep trying. "
          "If you can, shout for someone nearby.")
# The server refused the alert for good, or it could not be saved: nothing will be retried.
FAILED = "Your alert could not be sent. Shout for someone nearby."
CANCELLED = "Alert cancelled. No one was alerted."
CANCELLED_EARLIER_OPEN = "New alert cancelled. Your earlier alert is still open."
FALSE_ALARM = "Marked as a false alarm."
# Someone else closed it: the person may still need help, so tell them what to do.
FALSE_ALARM_BY_OTHERS = ("This alert was marked as a false alarm. "
                         "If you still need help, press HELP.")
FALSE_ALARM_FAILED = "Could not mark it as a false alarm."
RESOLVED = "This alert is closed."
TEST_MODE = "Test mode. Nothing was sent."


def accepted(unit: Optional[str] = None) -> str:
    if unit == "Control room":          # an admin accepted: not a "responder"
        return "The control room accepted. Help is on the way."
    who = f"A {unit} responder" if unit else "A responder"
    return f"{who} accepted. Help is on the way."


# -- the short conversation after an alert is delivered -----------------------
QUESTIONS = {
    "hurt": "Is anyone hurt?",
    "situation": "What is happening? Fire, medical, or danger?",
}
# Fixed words only: answer -> words that mean it. A phrase matching two answers
# is ignored (this also rejects an echo of the question itself).
ANSWER_WORDS = {
    "hurt": {"yes": ("yes", "yeah", "yep"), "no": ("no", "nope", "nobody")},
    "situation": {"fire": ("fire", "smoke", "burning"),
                  "medical": ("medical", "doctor", "ambulance", "sick"),
                  "danger": ("danger", "attack", "police", "thief", "intruder")},
}
