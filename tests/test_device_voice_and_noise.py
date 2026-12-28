"""Speech in UI simulation, quiet tab disconnects, and the cancel / control-room lines."""
import asyncio
import sys
import tempfile
import types
import unittest
from unittest import mock

from mteas import messages
from mteas.voice import SilentVoice, Voice
from pi import node as node_mod
from pi.ui_server import UiServer

try:
    from websockets.exceptions import ConnectionClosedError
except ImportError:                                        # pragma: no cover
    ConnectionClosedError = None


class FakeVoice(SilentVoice):
    def __init__(self, language=None):
        pass


class SimulateVoiceTests(unittest.TestCase):
    def voice_for(self, *flags):
        seen = []

        def run(node, **kw):
            seen.append(node.voice)

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(node_mod, "Voice", FakeVoice), \
                mock.patch.object(node_mod.Node, "run", run), \
                mock.patch("pi.ui_server.UiServer"), mock.patch("pi.ui_server.UiBridge"), \
                mock.patch.object(node_mod.signal, "signal"):
            node_mod.main(["--device-token", "dev_x", "--config", f"{d}/none.json",
                           "--log-file", f"{d}/ev.log", "--spool", f"{d}/s.jsonl", *flags])
        return type(seen[0].inner)      # node.voice is the quiet-mode wrapper

    def test_simulate_alone_is_silent(self):
        self.assertIs(self.voice_for("--simulate"), SilentVoice)

    def test_simulate_with_ui_speaks(self):
        self.assertIs(self.voice_for("--simulate", "--ui-port", "8770"), FakeVoice)

    def test_no_voice_wins(self):
        self.assertIs(self.voice_for("--simulate", "--ui-port", "8770", "--no-voice"), SilentVoice)

    def test_tts_failure_logs_one_warning(self):
        def init():
            raise RuntimeError("no espeak")

        with mock.patch.dict(sys.modules, {"pyttsx3": types.SimpleNamespace(init=init)}), \
                self.assertLogs("mteas.voice", "WARNING") as logs:
            voice = Voice()
            voice.speak("one")
            voice.speak("two")
        self.assertEqual(len(logs.output), 1)
        self.assertIn("Speech is off", logs.output[0])
        self.assertIn("no espeak", logs.output[0])


class FakeBridge:
    def __init__(self):
        self.sinks = []

    def snapshot(self):
        return [{"type": "state"}]

    def add_sink(self, sink):
        self.sinks.append(sink)

    def remove_sink(self, sink):
        self.sinks.remove(sink)


class FakeSocket:
    def __init__(self, error):
        self.error = error

    async def send(self, data):
        raise self.error

    async def __aiter__(self):
        await asyncio.sleep(0.01)          # let the sender run (and fail) first
        raise self.error
        yield                              # pragma: no cover


@unittest.skipIf(ConnectionClosedError is None, "websockets not installed")
class DisconnectTests(unittest.TestCase):
    def test_abrupt_close_is_a_debug_line_only(self):
        bridge = FakeBridge()
        ws = FakeSocket(ConnectionClosedError(None, None))
        with self.assertLogs("mteas.ui", "DEBUG") as logs:
            asyncio.run(UiServer(bridge)._handler(ws))
        self.assertEqual([r.levelname for r in logs.records], ["DEBUG"])
        self.assertEqual(bridge.sinks, [])

    def test_other_errors_still_surface(self):
        bridge = FakeBridge()
        with self.assertRaises(ValueError), self.assertLogs("asyncio", "ERROR"):
            try:
                asyncio.run(UiServer(bridge)._handler(FakeSocket(ValueError("boom"))))
            finally:
                import gc
                gc.collect()               # the sender task's error is reported too
        self.assertEqual(bridge.sinks, [])


class WordingTests(unittest.TestCase):
    def test_cancelled(self):
        self.assertEqual(messages.CANCELLED, "Alert cancelled. No one was alerted.")

    def test_accepted(self):
        self.assertEqual(messages.accepted("Control room"),
                         "The control room accepted. Help is on the way.")
        self.assertEqual(messages.accepted("Fire"), "A Fire responder accepted. Help is on the way.")
        self.assertEqual(messages.accepted(), "A responder accepted. Help is on the way.")


if __name__ == "__main__":
    unittest.main()
