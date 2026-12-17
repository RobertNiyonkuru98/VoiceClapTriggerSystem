"""Live-feedback messages of the UI bridge (level / heard / window / mic). Fakes only: no mic, no network."""
import os
import time
import unittest

from pi.ui_server import UiBridge
from tests.test_ui_server import collector, make_node, wait_for


class FakeClock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class FakeListener:
    """Stands in for mteas.listener.Listener: no mic; the test drives the hooks."""
    def __init__(self):
        self._running = True
        self._thread = type("T", (), {"is_alive": lambda s: True})()

    def start(self):
        pass

    def stop(self):
        self._running = False


class LiveFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.node, self.dir = make_node()
        self.clock = FakeClock()
        self.bridge = UiBridge(self.node, config_path=os.path.join(self.dir, "cfg.json"), now=self.clock,
                               mic_lister=lambda: [{"id": "3", "name": "USB Mic"}])
        self.bridge.start()
        self.addCleanup(self.bridge.close)
        self.out, sink = collector()
        self.bridge.add_sink(sink)
        self.hooks = self.bridge.listener_hooks()

    def of(self, typ):
        return [m for m in self.out if m["type"] == typ]

    # ---- level
    def test_level_throttled_to_about_ten_per_second_and_keeps_peak(self):
        for i in range(30):                       # 30 blocks of 20 ms = 0.6 s
            self.clock.t += 0.02
            self.hooks["on_mic_level"](500.0 if i != 3 else 4000.0)
        lv = self.of("level")
        self.assertTrue(4 <= len(lv) <= 7, len(lv))
        self.assertEqual(lv[0]["source"], "mic")
        self.assertTrue(all(0 <= m["value"] <= 1 for m in lv))
        self.assertEqual(max(m["value"] for m in lv), 0.8)   # the clap-like peak survived throttling
        self.assertIsNotNone(lv[0]["threshold"])

    def test_level_clamped_and_threshold_scaled(self):
        self.node.system.clap.threshold = 2500
        self.clock.t += 1
        self.hooks["on_mic_level"](99999)
        m = self.of("level")[0]
        self.assertEqual((m["value"], m["threshold"]), (1.0, 0.5))

    # ---- heard
    def test_heard_matched_and_unmatched(self):
        self.hooks["on_heard"]("keyword", "hello there", False)
        self.hooks["on_heard"]("keyword", "help me", True)
        self.hooks["on_heard"]("modifier", "fire", True)
        h = self.of("heard")
        self.assertEqual([(m["stage"], m["text"], m["matched"]) for m in h],
                         [("keyword", "hello there", False), ("keyword", "help me", True),
                          ("modifier", "fire", True)])
        self.assertTrue(all(isinstance(m["ts"], float) for m in h))

    def test_heard_ignores_junk(self):
        self.hooks["on_heard"]("bogus", "x", True)
        self.hooks["on_heard"]("keyword", "", True)
        self.assertEqual(self.of("heard"), [])

    def test_real_listener_reports_unmatched_phrase_without_touching_engine(self):
        """Wiring check with the REAL Listener, a fake stream and a fake recogniser."""
        from mteas.listener import Listener
        cfg = self.node.cfg
        cfg.modifier_window_seconds = 0.05
        cfg.mic_block_size = 10
        cfg.mic_sample_rate = 1000

        class Stream:
            def read(self, n, exception_on_overflow=True):
                time.sleep(0.01)
                return b"\x00\x00" * n

            def close(self):
                pass

        lst = Listener(cfg, self.node.system, self.node.voice, stream_factory=Stream,
                       recognizer=lambda f, r: "good morning", **self.hooks)
        lst._running = True
        lst.run_cycle(Stream())
        self.assertEqual(self.node.system.state, "IDLE")      # no match -> state machine untouched
        h = self.of("heard")
        self.assertEqual((h[0]["stage"], h[0]["text"], h[0]["matched"]), ("keyword", "good morning", False))
        self.assertIn("keyword", [m["name"] for m in self.of("window")])
        self.assertTrue(self.of("level"))

    def test_real_listener_matched_keyword_then_window_sequence(self):
        from mteas.listener import Listener
        cfg = self.node.cfg
        cfg.modifier_window_seconds = 0.05
        cfg.clap_window_seconds = 0.05
        cfg.mic_block_size = 10
        cfg.mic_sample_rate = 1000
        cfg.keyword = "help"
        self.node.system.keyword.keyword = "help"

        class Stream:
            def read(self, n, exception_on_overflow=True):
                time.sleep(0.01)
                return b"\x00\x00" * n

            def close(self):
                pass

        class Voice:
            def speak(self, *_):
                pass

            def wait(self):
                pass

        lst = Listener(cfg, self.node.system, Voice(), stream_factory=Stream,
                       recognizer=lambda f, r: "please help me", **self.hooks)
        lst._running = True
        lst.run_cycle(Stream())
        h = self.of("heard")
        self.assertEqual((h[0]["matched"], h[0]["text"]), (True, "please help me"))
        names = [m["name"] for m in self.of("window")]
        self.assertLess(names.index("keyword"), names.index("claps"))
        self.assertEqual(names[-1], "idle")

    # ---- window
    def test_window_dedup_and_idle(self):
        self.hooks["on_window"]("claps", 6.0)
        self.hooks["on_window"]("claps", 6.0)           # same -> dropped
        self.hooks["on_window"]("claps", 5.2)
        self.hooks["on_window"]("idle", 3.0)
        self.hooks["on_window"]("nonsense", 1.0)        # ignored
        w = self.of("window")
        self.assertEqual([(m["name"], m["seconds_left"]) for m in w],
                         [("claps", 6.0), ("claps", 5.2), ("idle", None)])

    # ---- mic status
    def test_mic_simulated_and_unavailable_snapshot(self):
        self.node.simulate = True
        m = [x for x in self.bridge.snapshot() if x["type"] == "mic"][0]
        self.assertEqual((m["status"], m["name"]), ("simulated", None))
        self.node.simulate = False
        m = [x for x in self.bridge.snapshot() if x["type"] == "mic"][0]
        self.assertEqual(m["status"], "unavailable")

    def test_mic_live_then_error_then_recovered(self):
        self.node.listener = FakeListener()
        m = self.bridge.mic_msg()
        self.assertEqual((m["status"], m["name"]), ("live", "System default microphone"))
        self.bridge._note_listener_status("Listener error: [Errno -9996] Invalid input device - retrying in 5s")
        self.assertEqual(self.of("mic")[-1]["status"], "unavailable")
        self.bridge._note_listener_status("Listener error: stream closed - retrying in 5s")
        self.assertEqual(self.of("mic")[-1]["status"], "error")
        self.bridge._note_listener_status("Calibrated threshold: 900 - listening (say the keyword)")
        self.assertEqual(self.of("mic")[-1]["status"], "live")
        n = len(self.of("mic"))
        self.bridge._note_listener_status("Calibrated threshold: 900 - listening (say the keyword)")
        self.assertEqual(len(self.of("mic")), n)         # unchanged -> no duplicate

    def test_mic_name_after_selection_and_start_stop(self):
        self.bridge.listener_factory = FakeListener
        out, reply = collector()
        self.bridge.handle_message('{"type":"list_mics"}', reply)
        self.assertTrue(wait_for(lambda: any(m["type"] == "mics" for m in out)))
        self.bridge.handle_message('{"type":"set_config","config":{"mic":"3"}}', reply)
        self.bridge.handle_message('{"type":"start"}', reply)
        self.assertTrue(wait_for(lambda: any(m["status"] == "live" for m in self.of("mic"))))
        self.assertEqual(self.of("mic")[-1]["name"], "USB Mic")
        self.bridge.handle_message('{"type":"stop"}', reply)
        self.assertTrue(wait_for(lambda: self.of("mic")[-1]["status"] == "unavailable"))

    # ---- calibration + backward compatibility
    def test_calibration_level_still_has_value_and_source(self):
        def reader(cfg, cb):
            cb(1000.0)
            return [1000.0, 1100.0]
        bridge = UiBridge(self.node, ambient_reader=reader)
        got, reply = collector()
        bridge.handle_message('{"type":"calibrate"}', reply)
        self.assertTrue(wait_for(lambda: any(m.get("status") == "done" for m in got)))
        lv = [m for m in got if m["type"] == "level"] or []
        # level goes to sinks (publish), not reply
        sunk = []
        bridge.add_sink(sunk.append)
        bridge.handle_message('{"type":"calibrate"}', reply)
        self.assertTrue(wait_for(lambda: any(m["type"] == "level" for m in sunk)))
        m = [m for m in sunk if m["type"] == "level"][0]
        self.assertEqual((m["value"], m["source"], m["threshold"]), (0.2, "calibration", None))
        self.assertEqual(lv, [])

    def test_old_protocol_messages_unchanged(self):
        snap = {m["type"]: m for m in self.bridge.snapshot()}
        self.assertEqual(set(snap["state"]), {"type", "state", "claps", "required", "countdown",
                                              "countdown_total", "message", "category"})
        self.assertTrue(set(snap["config"]["config"]) >= {"keyword", "mic", "device_token_masked"})
        self.assertEqual(list(snap).index("mic"), 4)             # appended after the original four

    def test_node_hooks_registered_for_node_run_listener(self):
        for k in ("on_heard", "on_window", "on_mic_level"):
            self.assertIn(k, self.node.listener_hooks)


if __name__ == "__main__":
    unittest.main()
