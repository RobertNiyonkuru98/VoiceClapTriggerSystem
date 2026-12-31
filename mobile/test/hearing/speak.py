#!/usr/bin/env python3
"""Synthetic speech through the recogniser, the way EarsPlugin.java reads a recording.

    python3 test/hearing/speak.py <vosk model folder> <heard.json>
    node test/hearing/check.mjs <heard.json>

Needs espeak-ng, node and `pip install vosk==0.3.45` (the phone has vosk-android 0.3.75, the same
model). A robot voice with added noise is not a person in a room: the counts compare one rule with
another, they do not say how often a real phone will hear someone.
"""
import array
import io
import json
import multiprocessing
import os
import random
import subprocess
import sys
import wave
from pathlib import Path

from vosk import KaldiRecognizer, Model, SetLogLevel

RATE, BLOCK = 16000, 372
MOBILE = Path(__file__).resolve().parents[2]
VOICES = ["en-us", "en-gb", "en-us+f3", "en-gb+f4", "en-us+m3", "en-gb-scotland", "en-029", "en-gb-x-rp+m7"]
# speech and room loudness as measured on a TECNO Spark 10C, then a quieter and a noisier case,
# then a word with its end lost (seconds cut off)
ALTERNATIVES = 3
# unrelated words not looked at while the rules were chosen from the list above
HELD_OUT = ["cheese", "water", "table", "morning", "mother", "window", "money", "better", "liar", "piece", "sit",
            "wealthy", "shirt", "spoke", "stoke", "dinner", "later", "heart", "quiet", "thank you", "okay", "mine",
            "lease", "tyre"]
CONDITIONS = {"clear": (500, 50, 0), "quiet": (250, 50, 0), "noisy": (500, 150, 0), "clipped": (500, 50, 0.12)}
SIMILAR = ["hell", "hello", "held", "hill", "helm", "health", "yelp", "hope", "heap", "shelf", "hair", "how",
           "kelp", "hen", "head", "elf", "held on", "hello there", "go to hell", "well", "health and safety"]
UNRELATED_WORDS = ["banana", "please", "polite", "hire", "tired", "wealth", "well", "hello", "fine", "four",
                   "dancer", "hell", "nothing", "yes", "no", "what"]
SENTENCES = [
    "the weather is nice today", "can you pass the salt please", "we are going to the market tomorrow",
    "I told him about the meeting", "she has a yellow dress", "the children are playing outside",
    "turn the television down a little", "what time is dinner", "my phone is on the table",
    "he works at the hospital", "let us watch the football match", "I will call you later tonight",
    "the bus was late again", "please close the door", "this soup is very hot", "how much does it cost",
    "they held a party last night", "the hotel is on the hill", "I feel a bit tired", "put the kettle on",
    "where did you leave the keys", "the shop opens at eight", "hello how are you doing",
    "well that is a good idea", "tell them I said hello", "the price of food has gone up",
    "it rained all night long", "do you want some more tea", "we need to buy some bread",
]
# "HELP three times": said as asked; a similar word three times; ordinary talk with "help" in it
THRICE = ["help help help", "help, help, help", "help me, help me, help me"]
REPEATED = ["hell hell hell", "held held held", "health health health", "hello hello hello", "yelp yelp yelp",
            "hill hill hill", "shelf shelf shelf", "heap heap heap", "hell no, go to hell, what the hell"]
TALK = ["can you help me with the bags", "I will help you and then you help me",
        "she said help yourself to the food", "we need help with the garden this week"]
ASKED = {"police": "danger", "health": "health", "fire": "fire", "ambulance": "health"}


def grammars():
    code = "import('./src/lib/claps.js').then(c => console.log(JSON.stringify([c.KEYWORD_GRAMMAR, c.SERVICE_GRAMMAR])))"
    return json.loads(subprocess.check_output(["node", "-e", code], cwd=MOBILE))


def speak(text, voice, speed):
    """One line at 16 kHz with the silence around it cut off."""
    wav = subprocess.check_output(["espeak-ng", "-v", voice, "-s", str(speed), "--stdout", text])
    with wave.open(io.BytesIO(wav)) as w:
        rate = w.getframerate()
        # a streamed header does not know its length: read to the end
        raw = array.array("h", w.readframes(1 << 24))
    out = []
    for i in range(int(len(raw) * RATE / rate) - 1):
        at = i * rate / RATE
        j = int(at)
        out.append(raw[j] + (raw[j + 1] - raw[j]) * (at - j))
    loud = [i for i, x in enumerate(out) if abs(x) >= 200]
    return out[loud[0]:loud[-1] + 1]


def window(speech, level, noise, cut=0, seed=1):
    """A 4.5 second recording: room noise, with the line one second in."""
    rnd = random.Random(seed)
    speech = speech[:len(speech) - int(cut * RATE)]
    if speech:
        gain = level / (sum(map(abs, speech)) / len(speech))
        speech = [x * gain for x in speech]
    out = [0] * RATE + speech
    out += [0] * max(RATE, int(4.5 * RATE) - len(out))
    # gauss with sigma 1.25*n has an average amplitude of about n
    return array.array("h", (max(-32768, min(32767, int(x + rnd.gauss(0, noise * 1.25)))) for x in out)).tobytes()


def read(pcm, grammar=None):
    rec = KaldiRecognizer(MODEL, RATE, json.dumps(grammar)) if grammar else KaldiRecognizer(MODEL, RATE)
    text = []
    for at in range(0, len(pcm), BLOCK * 2):
        if rec.AcceptWaveform(pcm[at:at + BLOCK * 2]):
            text.append(json.loads(rec.Result())["text"])
    text.append(json.loads(rec.FinalResult())["text"])
    return " ".join(t for t in text if t)


def guesses(pcm):
    """The open reading's best few (claps.js ALTERNATIVES), as EarsPlugin.guesses."""
    rec = KaldiRecognizer(MODEL, RATE)
    rec.SetMaxAlternatives(ALTERNATIVES)
    results = []
    for at in range(0, len(pcm), BLOCK * 2):
        if rec.AcceptWaveform(pcm[at:at + BLOCK * 2]):
            results.append(json.loads(rec.Result()))
    results.append(json.loads(rec.FinalResult()))
    return [a["text"].strip() for r in results for a in r.get("alternatives", [])]


def one(case):
    speech = speak(case["said"], case["voice"], case["speed"]) if case["said"] else []
    pcm = window(speech, *case["sound"])
    text = read(pcm)
    listed = read(pcm, case["grammar"]) if text else ""  # as on the phone
    best = guesses(pcm) if text and case["window"] == "service" else []
    return {k: case[k] for k in ("window", "kind", "said", "want", "condition")} | {"text": text, "listed": listed, "guesses": best}


def cases():
    keyword, service = grammars()
    out = []

    def add(win, kind, said, voice, condition="clear", speed=160, want=None, sound=None):
        out.append({"window": win, "kind": kind, "said": said, "voice": voice, "speed": speed, "want": want,
                    "condition": condition, "sound": sound or CONDITIONS[condition],
                    "grammar": keyword if win == "keyword" else service})

    for condition in CONDITIONS:
        for voice in VOICES:
            for speed in (130, 170):
                for said in ("help", "help me"):
                    add("keyword", "asked", said, voice, condition, speed)
    for voice in VOICES[:5]:
        for said in SIMILAR:
            add("keyword", "similar", said, voice, speed=150)
        for said in UNRELATED_WORDS:
            add("service", "word", said, voice, speed=150)
    for said in HELD_OUT:
        for voice in VOICES[:5]:
            add("service", "held", said, voice, speed=150)
    for condition in CONDITIONS:
        for voice in VOICES:
            for said in THRICE:
                add("keyword", "thrice", said, voice, condition, 150)
    for voice in VOICES[:5]:
        for kind, lines in (("repeated", REPEATED), ("talk", TALK)):
            for said in lines:
                add("keyword", kind, said, voice, speed=150)
    for said in SENTENCES:
        for voice in VOICES[:4]:
            add("keyword", "sentence", said, voice, speed=165)
        for voice in VOICES[:3]:
            add("service", "sentence", said, voice, speed=165)
    for condition in ("clear", "quiet", "noisy"):
        for voice in VOICES:
            for said, want in ASKED.items():
                add("service", "asked", said, voice, condition, 150, want)
    for i, noise in enumerate((40, 50, 80, 150, 300, 600)):
        for win in ("keyword", "service"):
            add(win, "noise", "", "en-us", sound=(0, noise, 0, i))
    return out


MODEL = None


def load(path):
    global MODEL
    SetLogLevel(-1)
    MODEL = Model(path)


if __name__ == "__main__":
    model, target = sys.argv[1], sys.argv[2]
    todo = cases()
    print(f"{len(todo)} recordings")
    with multiprocessing.Pool(min(int(os.environ.get("HEARING_WORKERS", 4)), os.cpu_count() or 1), load, (model,)) as pool:
        heard = pool.map(one, todo, chunksize=4)
    Path(target).write_text(json.dumps(heard))
