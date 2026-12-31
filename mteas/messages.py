"""Every line the device says about an alert, in one place (easy to translate).

Honesty rule: never say help is coming before a responder has ACCEPTED the alert.
The device screen has its own copy of these lines in device/src/lib/alertText.js.
"""
from __future__ import annotations

import re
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

# -- connection and power: said once, when it changes ---------------------------
CONNECTION_LOST = ("No connection to the help centre. The HELP button still saves your alert. "
                   "If you are in danger, shout for someone nearby.")
CONNECTION_BACK = "The connection is back."
ON_BATTERY = "The power is off. The device is running on its battery."
BATTERY_LOW = "The battery is low. The device may stop soon. Connect the power."
POWER_BACK = "The power is back."

# -- backup text message: never say that anyone received it ---------------------
BACKUP_SENT = ("A backup text was sent to the people you chose. "
               "We do not know if they got it.")
BACKUP_DEMO = "This is a demo of the backup text. No real text message was sent."
BACKUP_FAILED = "The backup text could not be sent."
LISTENING = "A responder can hear you."
VOICE_OFF = "Voice triggers are off. Please use the help button."
SAY_MODIFIER = "Speak the modifier word now, or stay silent."


def keyword_heard(claps: int, keep_saying: Optional[str] = None) -> str:
    """`keep_saying`: the keyword, if saying it three times is turned on."""
    if keep_saying:
        return f"Keyword heard. Clap {claps} times, or keep saying {keep_saying}."
    return f"Keyword heard. Begin the {claps} clap sequence."


def repeat_heard(keyword: str) -> str:
    return f"I heard {keyword} three times. Say Police, Health or Fire, or stay silent."


def claps_heard(count: int) -> str:
    return f"You clapped {count} times."


def modifier_received(word: str) -> str:
    return f"Modifier received: {word}."


def countdown(seconds: int, category: str) -> str:
    return f"Emergency alert in {seconds} seconds. Category: {category}. Press stop to cancel."


# -- a failed attempt: what went wrong, one more go, then the button ------------
def retry_claps(count: int, required: int, keep_saying: Optional[str] = None) -> str:
    heard = ("I did not hear a clap." if count == 0
             else f"I heard {count} clap{'' if count == 1 else 's'}.")
    also = f", or keep saying {keep_saying}" if keep_saying else ""
    return f"{heard} Clap {required} times again{also}."


RETRY_WORD = "I did not understand the word. Clap again, then say Police, Health or Fire."
ATTEMPT_FAILED = "That did not work. No new alert was sent. To get help, press the HELP button."

# -- practice mode: nothing is sent, and every line says so ---------------------
PRACTICE_ON = ("Practice mode. Nothing is sent and no one will come. "
               "For real help, hold the HELP button.")
PRACTICE_REMINDER = "This is practice. Nothing is sent."
PRACTICE_SENT = "Practice. A real alert would be sent now. Nothing was sent."
PRACTICE_COMING = ("Practice. When a responder accepts a real alert, you hear: help is on the way. "
                   "This time no one is coming.")
PRACTICE_CANCELLED = "Practice. Countdown stopped. Nothing was sent."
PRACTICE_ENDED = "Practice has ended. HELP now sends a real alert."
PRACTICE_NOT_NOW = "Your alert is still open. Practice later."


def accepted(unit: Optional[str] = None) -> str:
    if unit == "Control room":          # an admin accepted: not a "responder"
        return "The control room accepted. Help is on the way."
    who = f"A {unit} responder" if unit else "A responder"
    return f"{who} accepted. Help is on the way."


# -- watch my home (mteas.watch): the door while asleep or away ----------------
WATCH_SLEEPING = "Watching the door while you sleep."
WATCH_LEAVING = "Watch is starting. Go out and close the door."
WATCH_AWAY = "Watching the door. You are away."
WATCH_OFF = "Watch is off. The door is not watched."
WATCH_CLOSE_DOOR = "Close the door first."
WATCH_NOT_CLOSED = ("The door is open, or the sensor is unplugged. "
                    "It is watched only after it is closed.")
WATCH_FAULT = "The door sensor is not working. The door is not watched."
WATCH_RESTARTED = "The device restarted. The watch is still on."
WATCH_INTERRUPTED = ("The device restarted during the door warning. No alert was sent. "
                     "The watch is still on.")
WATCH_LOST = "The watch settings were lost. The door is not watched."
PRACTICE_WHILE_WATCHING = "Turn off the door watch before you practise."


def door_warning(seconds: int) -> str:
    return f"Door opened. Turn off the watch now, or police are told in {seconds} seconds."


# -- people around the home (never a responder: nothing here may sound official) --
PERSON_GOING = "Someone you chose says they are coming. This is not an official responder."
VOLUNTEER_GOING = "A community first responder says they are coming. This is not an official responder."


def person_going(name: str, kind: str) -> str:
    who = "a community first responder" if kind == "volunteer" else "someone you chose"
    return f"{name}, {who}, says they are coming. This is not an official responder."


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
                  "medical": ("medical", "health", "doctor", "ambulance", "sick"),
                  "danger": ("danger", "attack", "police", "thief", "intruder")},
}


# -- recorded voice -----------------------------------------------------------
# File name (without .wav) -> what that recording says, in English. A recording
# can not contain a changing word or number, so those lines are worded without.
VOICE_LINES = {
    "sending": SENDING,
    "delivered": DELIVERED,
    "escalated": ESCALATED,
    "queued": QUEUED,
    "failed": FAILED,
    "cancelled": CANCELLED,
    "cancelled_earlier_open": CANCELLED_EARLIER_OPEN,
    "false_alarm": FALSE_ALARM,
    "false_alarm_by_others": FALSE_ALARM_BY_OTHERS,
    "false_alarm_failed": FALSE_ALARM_FAILED,
    "resolved": RESOLVED,
    "test_mode": TEST_MODE,
    "connection_lost": CONNECTION_LOST,
    "connection_back": CONNECTION_BACK,
    "on_battery": ON_BATTERY,
    "battery_low": BATTERY_LOW,
    "power_back": POWER_BACK,
    "backup_sent": BACKUP_SENT,
    "backup_demo": BACKUP_DEMO,
    "backup_failed": BACKUP_FAILED,
    "accepted": accepted(),
    "accepted_police": accepted("Police"),
    "accepted_health": accepted("Health"),
    "accepted_fire": accepted("Fire"),
    "accepted_control_room": accepted("Control room"),
    "question_hurt": QUESTIONS["hurt"],
    "question_situation": QUESTIONS["situation"],
    "keyword_heard": "Keyword heard. Clap two times.",
    "keyword_heard_repeat": "Keyword heard. Clap two times, or keep saying the keyword.",
    "repeat_heard": "I heard you three times. Say Police, Health or Fire, or stay silent.",
    "claps_2": claps_heard(2),
    "claps_3": claps_heard(3),
    "claps_4": claps_heard(4),
    "retry_claps": "I did not hear enough claps. Please clap again.",
    "retry_word": RETRY_WORD,
    "attempt_failed": ATTEMPT_FAILED,
    "practice_on": PRACTICE_ON,
    "practice_reminder": PRACTICE_REMINDER,
    "practice_sent": PRACTICE_SENT,
    "practice_coming": PRACTICE_COMING,
    "practice_cancelled": PRACTICE_CANCELLED,
    "practice_ended": PRACTICE_ENDED,
    "practice_not_now": PRACTICE_NOT_NOW,
    "say_modifier": SAY_MODIFIER,
    "modifier_heard": "I heard your word.",
    "countdown_police": "Police alert soon. Press stop to cancel.",
    "countdown_health": "Health alert soon. Press stop to cancel.",
    "countdown_fire": "Fire alert soon. Press stop to cancel.",
    "countdown_general": "Sending your alert soon. Press stop to cancel.",
    "count_5": "5",
    "count_3": "3",
    "count_2": "2",
    "count_1": "1",
    "voice_off": VOICE_OFF,
    "listening": LISTENING,
    "watch_sleeping": WATCH_SLEEPING,
    "watch_leaving": WATCH_LEAVING,
    "watch_away": WATCH_AWAY,
    "watch_off": WATCH_OFF,
    "watch_close_door": WATCH_CLOSE_DOOR,
    "watch_not_closed": WATCH_NOT_CLOSED,
    "watch_fault": WATCH_FAULT,
    "watch_restarted": WATCH_RESTARTED,
    "watch_interrupted": WATCH_INTERRUPTED,
    "watch_lost": WATCH_LOST,
    "practice_while_watching": PRACTICE_WHILE_WATCHING,
    "door_warning": "Door opened. Turn off the watch now, or police are told.",
    "person_going": PERSON_GOING,
    "volunteer_going": VOLUNTEER_GOING,
}
_EXACT = {text: name for name, text in VOICE_LINES.items()}
_EXACT[keyword_heard(2)] = "keyword_heard"      # the recording says "two"
_EXACT["Emergency cancelled."] = "cancelled"    # desktop app
# Lines with a changing part. The desktop app words the countdown a bit differently.
_PATTERNS = (
    (r"Door opened\. Turn off the watch now, or police are told in \d+ seconds\.", "door_warning"),
    (r"Emergency alert in \d+ seconds\. Category: (police|danger)\. .*", "countdown_police"),
    (r"Emergency alert in \d+ seconds\. Category: health\. .*", "countdown_health"),
    (r"Emergency alert in \d+ seconds\. Category: fire\. .*", "countdown_fire"),
    (r"Emergency alert in \d+ seconds\. Category: general\. .*", "countdown_general"),
    (r"I (heard \d+ claps?|did not hear a clap)\. Clap \d+ times again(, or keep saying .+)?\.", "retry_claps"),
    (r"Keyword heard\. Clap 2 times, or keep saying .+\.", "keyword_heard_repeat"),
    (r"I heard .+ three times\. .*", "repeat_heard"),
    (r"Modifier received: .*", "modifier_heard"),
    (r".+, someone you chose, says they are coming\. .*", "person_going"),
    (r".+, a community first responder, says they are coming\. .*", "volunteer_going"),
)


def voice_name(text: str) -> Optional[str]:
    """The recording that stands for a spoken line, or None (computer speech)."""
    name = _EXACT.get(text)
    if name:
        return name
    return next((n for pattern, n in _PATTERNS if re.fullmatch(pattern, text)), None)
