"""Offline-by-default speech: engine choice, no fallback, model script (no vosk needed)."""
import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from mteas import messages
from mteas.configuration import Configuration, ConfigStore
from mteas.emergency_system import EmergencySystem
from mteas.event_logger import EventLogger
from mteas.listener import Listener
from mteas.speech import SpeechRecogniser
from mteas.voice import SilentVoice
from pi.ui_server import UiBridge

from tests.test_listener import make
from tests.test_ui_server import make_node

spec = importlib.util.spec_from_file_location(
    "get_speech_model", Path(__file__).resolve().parent.parent / "scripts" / "get_speech_model.py")
fetch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch)


class EngineChoiceTests(unittest.TestCase):
    def test_default_is_offline(self):
        self.assertEqual(Configuration().speech_engine, "vosk")

    def test_saved_profile_holding_the_old_default_becomes_offline(self):
        cfg = Configuration.from_dict({"keyword": "jesus", "keyword_engine": "google"})
        self.assertEqual((cfg.keyword_engine, cfg.speech_engine), ("vosk", "vosk"))

    def test_google_is_an_explicit_choice_that_survives_saving(self):
        store = ConfigStore.default()
        store.current.choose_engine("google")
        path = os.path.join(tempfile.mkdtemp(), "c.json")
        store.save(path)
        self.assertEqual(ConfigStore.load(path).current.speech_engine, "google")
        store.current.choose_engine("vosk")
        self.assertFalse(store.current.online_speech_opt_in)


class NoFallbackTests(unittest.TestCase):
    def setUp(self):
        self.google = mock.MagicMock()
        self.env = mock.patch.dict(os.environ, {"MTEAS_VOSK_MODEL": tempfile.mkdtemp()})
        self.mods = mock.patch.dict(sys.modules, {"speech_recognition": self.google})
        self.env.start()
        self.mods.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.mods.stop)

    def build(self):
        store = ConfigStore.default()
        system = EmergencySystem(store, EventLogger(os.path.join(tempfile.mkdtemp(), "e.log")))
        self.opened, self.status, self.said = [], [], []
        voice = SilentVoice()
        voice.speak = lambda text, **kw: self.said.append(text)
        listener = Listener(store.current, system, voice, on_status=self.status.append,
                            stream_factory=lambda: self.opened.append(1))
        return listener, system

    def test_missing_model_stops_voice_triggers_and_help_still_works(self):
        for vosk in (mock.MagicMock(), None):           # model missing / package missing
            with mock.patch.dict(sys.modules, {"vosk": vosk}):
                listener, system = self.build()
                listener.run()                          # returns at once
                self.assertEqual(self.opened, [])       # the microphone is never opened
                self.assertIn("Voice triggers are OFF", self.status[-1])
                self.assertTrue(self.said)
                self.assertTrue(system.inject_button())
                self.assertTrue(system.alert.is_active())
        self.assertEqual(self.google.mock_calls, [])

    def test_unknown_keyword_is_reported(self):
        model = mock.MagicMock()
        model.vosk_model_find_word.return_value = -1
        with mock.patch("mteas.speech.load_model", return_value=model):
            self.assertIn("'help'", SpeechRecogniser(Configuration()).problem())


class GrammarTests(unittest.TestCase):
    def test_keyword_and_category_are_not_constrained(self):
        listener, system, stream, _ = make(claps_at=(0.3, 1.0))
        said, seen = iter(["jesus", "fire"]), []

        class Recogniser:
            takes_words = True

            def __call__(self, frames, rate, words=None):
                seen.append(words)
                return next(said)

        listener.recognizer = Recogniser()
        listener.run_cycle(stream)
        self.assertIsNone(seen[0])       # keyword: open vocabulary
        self.assertIsNone(seen[1])       # category: open vocabulary too
        self.assertEqual(system.state, "COUNTDOWN")

    def test_answer_window_passes_the_answer_words(self):
        listener, _, stream, _ = make()
        seen = []

        class Talk:
            lock = threading.Lock()

            def listening_token(self):
                return (1, "hurt")

            def heard(self, token, phrase):
                pass

        class Recogniser:
            takes_words = True

            def __call__(self, frames, rate, words=None):
                seen.append(words)
                return ""

        listener.conversation, listener.recognizer = Talk(), Recogniser()
        listener.run_cycle(stream)
        self.assertEqual(seen, [[w for ws in messages.ANSWER_WORDS["hurt"].values() for w in ws]])


class DeviceScreenTests(unittest.TestCase):
    def setUp(self):
        self.node, folder = make_node()
        self.bridge = UiBridge(self.node, config_path=os.path.join(folder, "cfg.json"))

    def test_screen_is_told_why_voice_triggers_are_off(self):
        self.node.listener = mock.Mock(speech_problem=lambda: "the speech model is missing",
                                       _running=False, _thread=None)
        msg = self.bridge.mic_msg()
        self.assertEqual((msg["status"], msg["detail"]), ("no_speech", "the speech model is missing"))

    def test_choosing_google_on_the_screen_is_the_opt_in(self):
        for engine in ("google", "vosk"):
            self.bridge.handle_message(json.dumps({"type": "set_config", "config": {"engine": engine}}),
                                       lambda m: None)
            self.assertEqual(self.node.cfg.speech_engine, engine)


class ModelScriptTests(unittest.TestCase):
    def archive(self, *names):
        path = Path(tempfile.mkdtemp()) / "m.zip"
        with zipfile.ZipFile(path, "w") as z:
            for name in names:
                z.writestr(name, "x")
        return path

    def test_extracts_the_model_folder(self):
        out = Path(tempfile.mkdtemp())
        fetch.extract(self.archive(f"{fetch.NAME}/am/final.mdl"), out)
        self.assertTrue((out / fetch.NAME / "am" / "final.mdl").is_file())

    def test_refuses_paths_outside_the_model_folder(self):
        for bad in ("../evil", f"{fetch.NAME}/../../evil", "/etc/evil", "other/file", f"{fetch.NAME}\\..\\evil"):
            with self.assertRaises(SystemExit, msg=bad):
                fetch.extract(self.archive(bad), Path(tempfile.mkdtemp()))


if __name__ == "__main__":
    unittest.main()
