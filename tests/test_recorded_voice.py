"""Recorded voice lines (no sound card or speech engine needed)."""
import importlib.util
import sys
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from unittest import mock

from mteas import messages, recorded
from mteas.voice import Voice

spec = importlib.util.spec_from_file_location(
    "missing_voice_files", Path(__file__).resolve().parent.parent / "scripts" / "missing_voice_files.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def write_wav(path: Path, seconds: float = 0.1) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * int(8000 * seconds))


class Engine:
    def __init__(self):
        self.said = []

    def say(self, text):
        self.said.append(text)

    def runAndWait(self):
        pass

    def stop(self):
        pass


class Folder(unittest.TestCase):
    def setUp(self):
        root = Path(tempfile.mkdtemp())
        self.folder = root / "xx"
        self.folder.mkdir()
        patch = mock.patch.object(recorded, "voices_dir", lambda: root)
        patch.start()
        self.addCleanup(patch.stop)


class NameTests(unittest.TestCase):
    def test_every_line_has_its_name(self):
        for name, text in messages.VOICE_LINES.items():
            self.assertEqual(messages.voice_name(text), name)

    def test_lines_with_changing_parts(self):
        for text, name in (
                (messages.countdown(10, "police"), "countdown_police"),
                (messages.countdown(5, "general"), "countdown_general"),
                (messages.retry_claps(1, 2), "retry_claps"),
                (messages.retry_claps(0, 2), "retry_claps"),
                (messages.modifier_received("smoke"), "modifier_heard"),
                (messages.keyword_heard(2), "keyword_heard"),
                (messages.keyword_heard(3), None),             # the recording says "two"
                (messages.claps_heard(9), None),
                (messages.countdown(10, "flood"), None),       # a household's own category
        ):
            self.assertEqual(messages.voice_name(text), name, text)


class VoiceTests(Folder):
    def voice(self, engine, language="xx"):
        with mock.patch.object(Voice, "_start", lambda self, ready: ready.set()):
            v = Voice(lambda: language)
        v._engine = engine
        threading.Thread(target=v._worker, daemon=True).start()
        self.addCleanup(v._q.put, None)
        return v

    def test_recording_is_played_and_other_lines_are_spoken(self):
        write_wav(self.folder / "sending.wav")
        engine, played = Engine(), []
        with mock.patch.object(recorded, "play", lambda path, cut: played.append(path.name) or True):
            v = self.voice(engine)
            v.speak(messages.SENDING, interrupt=False)
            v.speak(messages.DELIVERED, interrupt=False)
            v.wait(2.0)
        self.assertEqual((played, engine.said, v.busy), (["sending.wav"], [messages.DELIVERED], False))

    def test_falls_back_when_the_file_can_not_be_played(self):
        (self.folder / "sending.wav").write_bytes(b"not audio")
        engine = Engine()
        v = self.voice(engine)
        v.speak(messages.SENDING)
        v.wait(2.0)
        self.assertEqual(engine.said, [messages.SENDING])

    def test_no_language_means_computer_speech(self):
        write_wav(self.folder / "sending.wav")
        engine = Engine()
        v = self.voice(engine, language="")
        v.speak(messages.SENDING)
        v.wait(2.0)
        self.assertEqual(engine.said, [messages.SENDING])

    def test_stop_cuts_a_recording_and_wait_returns(self):
        write_wav(self.folder / "sending.wav")
        started, stopped = threading.Event(), threading.Event()

        def play(path, cut):
            started.set()
            while not cut():
                stopped.wait(0.01)
            stopped.set()
            return True

        engine = Engine()
        with mock.patch.object(recorded, "play", play):
            v = self.voice(engine)
            v.speak(messages.SENDING)
            self.assertTrue(started.wait(2.0))
            self.assertTrue(v.busy)
            v.wait(0.1)                 # gives up, as with computer speech
            self.assertTrue(v.busy)
            v.stop()
            self.assertTrue(stopped.wait(2.0))
            v.wait(2.0)
        self.assertEqual((v.busy, engine.said), (False, []))

    def test_recordings_play_without_text_to_speech(self):
        write_wav(self.folder / "sending.wav")
        played = []
        with mock.patch.object(recorded, "play", lambda path, cut: played.append(path.name) or True):
            v = self.voice(None)
            v.speak(messages.SENDING)
            v.speak(messages.DELIVERED, interrupt=False)      # no file, no engine: skipped
            v.wait(2.0)
        self.assertEqual((played, v.generation), (["sending.wav"], 1))


@unittest.skipIf(sys.platform == "win32", "aplay")
class AplayTests(Folder):
    def run_play(self, command, cut=lambda: False):
        real = recorded.subprocess.Popen
        write_wav(self.folder / "a.wav")
        with mock.patch.object(recorded.subprocess, "Popen",
                               lambda args, **kw: real([sys.executable, "-c", command], **kw)):
            return recorded.play(self.folder / "a.wav", cut)

    def test_result_follows_the_player(self):
        self.assertTrue(self.run_play("pass"))
        self.assertFalse(self.run_play("raise SystemExit(1)"))

    def test_cut_kills_the_player(self):
        self.assertTrue(self.run_play("import time; time.sleep(60)", cut=lambda: True))


class MissingScriptTests(Folder):
    def test_lists_what_is_missing_or_broken(self):
        write_wav(self.folder / "sending.wav")
        (self.folder / "delivered.wav").write_bytes(b"junk")
        rows = {file: problem for file, _, problem in script.missing(self.folder)}
        self.assertNotIn("sending.wav", rows)
        self.assertEqual((rows["delivered.wav"], rows["queued.wav"]), ("not a playable WAV", "missing"))
        self.assertEqual(len(rows), len(messages.VOICE_LINES) - 1)


if __name__ == "__main__":
    unittest.main()
