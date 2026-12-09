"""Drive the REAL gui.app.ListenerThread with a fake mic, headless.

Skipped automatically when PyQt6 is not installed (backend-only CI).
"""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtCore import QThread
    from PyQt6.QtWidgets import QApplication
    from gui.app import ListenerThread
    HAVE_QT = True
except Exception:  # PyQt6 (or a Qt platform lib) missing
    HAVE_QT = False

from tests.test_listener import make


@unittest.skipUnless(HAVE_QT, "PyQt6 not installed")
class ListenerThreadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_keyword_claps_modifier_reaches_countdown(self):
        listener, system, stream, clock = make(claps_at=(0.3, 1.0))
        thread = ListenerThread(
            system.config, system, listener.voice,
            stream_factory=lambda: stream,
            recognizer=listener.recognizer, clock=clock)
        self.assertIsInstance(thread, QThread)
        status, progress, levels = [], [], []
        thread.status.connect(status.append)
        thread.clapProgress.connect(progress.append)
        thread.micLevel.connect(levels.append)

        system.config.auto_calibrate_on_start = False
        # stop once the chain is done so the blocking loop returns
        orig = system.inject_modifier
        def stopping(mod=None):
            orig(mod)
            thread.stop_listening()
        system.inject_modifier = stopping

        thread.start()
        self.assertTrue(thread.wait(20000), "listener thread did not finish")
        self.app.processEvents()   # deliver queued cross-thread signals

        self.assertEqual(system.state, "COUNTDOWN")
        self.assertEqual(system._pending_category, "fire")
        self.assertEqual(system._pending_claps, 2)
        self.assertTrue(levels)
        self.assertTrue(progress and "need 2" in progress[-1] and "s left" in progress[-1])
        self.assertTrue(any("Heard 'jesus'" in m for m in status))
        self.assertEqual(status[-1], "Stopped listening.")

    def test_mic_open_failure_emits_error_and_stops(self):
        listener, system, _, clock = make()
        def boom():
            raise OSError("no mic")
        thread = ListenerThread(system.config, system, listener.voice,
                                stream_factory=boom, recognizer=listener.recognizer,
                                clock=clock)
        errors = []
        thread.error.connect(errors.append)
        thread.start()
        self.assertTrue(thread.wait(10000))
        self.app.processEvents()
        self.assertEqual(errors, ["no mic"])


if __name__ == "__main__":
    unittest.main()
