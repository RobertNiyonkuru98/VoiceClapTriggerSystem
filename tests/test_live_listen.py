"""Live listening on the home device: off by default, household only, stops at once.
Fake socket, fake microphone, fake server."""
import array
import json
import queue
import threading
import time
import unittest

from mteas import messages
from mteas.configuration import ConfigStore, Configuration
from mteas.live_listen import FRAME_BYTES, QUEUE_FRAMES, LiveListen, Resampler, websocket_url
from pi.ui_server import UiBridge
from tests.test_listener import make as make_listener
from tests.test_safety_loop import make_node, wait_for


class FakeSocket:
    def __init__(self, url):
        self.url, self.sent, self.closed = url, [], False
        self.inbox = queue.Queue()
        self.quiet_server = False

    def send(self, data):
        self.sent.append(data)
        if isinstance(data, str) and json.loads(data)["type"] == "auth":
            self.inbox.put({"type": "go"})

    def recv(self, timeout=None):
        try:
            return json.dumps(self.inbox.get(timeout=timeout))
        except queue.Empty:
            raise TimeoutError

    def close(self):
        self.closed = True

    def audio(self):
        return [d for d in self.sent if isinstance(d, bytes)]

    def notes(self):
        return [json.loads(d) for d in self.sent if isinstance(d, str)]


class Client:
    base_url, device_token = "https://server.example/", "dev_tok"


class Home:
    """A LiveListen with every condition switchable."""

    def __init__(self, allowed=True, screen_confirms=True, **kw):
        self.cfg = Configuration(live_listening=allowed, mic_sample_rate=16000)
        self.quiet = False
        self.accepted = True
        self.mic = True
        self.screen = True
        self.said, self.frames, self.sockets = [], [], []

        def connect(url):
            self.sockets.append(FakeSocket(url))
            return self.sockets[-1]

        self.live = LiveListen(self.cfg, Client(), self.said.append, quiet=lambda: self.quiet,
                               accepted=lambda eid: self.accepted and eid == 7,
                               has_mic=lambda: self.mic, connect=connect, **kw)
        self.live.has_screen = lambda: self.screen
        self.confirming = screen_confirms
        self.screen_lock = threading.Lock()
        self.live.on_change(self.frames.append)
        self._stop = threading.Event()
        threading.Thread(target=self._screen, daemon=True).start()

    def _screen(self):
        while not self._stop.wait(0.05):
            with self.screen_lock:
                snap = self.live.snapshot()
                if snap and self.confirming:
                    self.live.screen_shown(snap["session"])

    def stop_confirming(self):
        with self.screen_lock:          # no confirmation is under way once this returns
            self.confirming = False

    def ask(self):
        self.live.on_status(7, {"listen": True})

    def start(self):
        self.ask()
        assert wait_for(self.live.tapping), "did not start"
        return self.sockets[-1]

    def speak(self, blocks=1):
        self.live.feed(array.array("h", [1000] * (1600 * blocks)).tobytes())

    def close(self):
        self.live.stop("shutdown")
        self._stop.set()


class Clock:
    """A LiveListen clock that only the test moves."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def home(self, **kw):
        h = Home(**kw)
        self.addCleanup(h.close)
        return h


class OptInTests(Base):
    def test_off_by_default_and_only_a_real_true_turns_it_on(self):
        self.assertIs(Configuration().live_listening, False)
        self.assertIs(ConfigStore.default().current.live_listening, False)
        self.assertIs(Configuration.from_dict({"keyword": "help"}).live_listening, False)
        for value in ("true", "false", 1, "yes", None):
            self.assertIs(Configuration.from_dict({"live_listening": value}).live_listening, False, value)
        self.assertIs(Configuration.from_dict({"live_listening": True}).live_listening, True)

    def test_a_server_can_not_turn_it_on(self):
        h = self.home(allowed=False)
        h.live.on_status(7, {"listen": True, "live_listening": True, "config": {"live_listening": True}})
        h.speak()
        time.sleep(0.2)
        self.assertEqual((h.sockets, h.frames, h.said), ([], [], []))
        self.assertIs(h.cfg.live_listening, False)
        self.assertFalse(h.live.available(7))

    def test_nothing_without_a_request_an_acceptance_a_screen_a_mic_or_in_quiet_mode(self):
        for change in ({"accepted": False}, {"screen": False}, {"mic": False}, {"quiet": True}):
            h = self.home()
            for k, v in change.items():
                setattr(h, k, v)
            h.ask()
            time.sleep(0.1)
            self.assertEqual(h.sockets, [], change)
        h = self.home()
        h.live.on_status(7, {"status": "accepted"})          # nobody pressed Listen
        h.live.on_status(8, {"listen": True})                # another alert
        time.sleep(0.1)
        self.assertEqual(h.sockets, [])

    def test_no_audio_without_a_screen_showing_the_sign(self):
        h = self.home(screen_confirms=False)
        import mteas.live_listen as module
        old, module.SCREEN_SHOW_S = module.SCREEN_SHOW_S, 0.3
        self.addCleanup(setattr, module, "SCREEN_SHOW_S", old)
        h.ask()
        h.speak(5)
        self.assertTrue(wait_for(lambda: h.frames and h.frames[-1]["on"] is False))
        self.assertEqual(h.sockets, [])


class SessionTests(Base):
    def test_sign_then_spoken_once_then_audio(self):
        h = self.home()
        ws = h.start()
        self.assertEqual(ws.url, "wss://server.example/ws/listen/device")
        self.assertEqual(ws.notes()[0], {"type": "auth", "token": "dev_tok", "event_id": 7})
        self.assertIs(h.frames[0]["on"], True)
        self.assertEqual(h.said, [messages.LISTENING])
        h.ask()                                             # asked again: still one session
        h.speak(2)
        self.assertTrue(wait_for(lambda: len(ws.audio()) == 2))
        self.assertEqual([len(f) for f in ws.audio()], [FRAME_BYTES, FRAME_BYTES])
        self.assertEqual((len(h.sockets), h.said), (1, [messages.LISTENING]))

    def stops(self, h, ws, act, reason):
        act()
        self.assertTrue(wait_for(lambda: ws.closed), reason)
        sent = len(ws.audio())
        h.speak(3)
        time.sleep(0.1)
        self.assertEqual(len(ws.audio()), sent, f"audio after {reason}")
        self.assertFalse(h.live.tapping())
        self.assertIs(h.frames[-1]["on"], False)
        self.assertEqual(ws.notes()[-1], {"type": "stop", "reason": reason})

    def test_everything_that_stops_it(self):
        for reason, act in (
            ("setting_off", lambda h: setattr(h.cfg, "live_listening", False)),
            ("quiet", lambda h: setattr(h, "quiet", True)),
            ("closed", lambda h: setattr(h, "accepted", False)),
            ("mic_lost", lambda h: setattr(h, "mic", False)),
            ("screen_lost", lambda h: setattr(h, "screen", False)),
            ("household", lambda h: h.live.stop_by_household(7)),
            ("server", lambda h: h.sockets[-1].inbox.put({"type": "end", "reason": "responder_left"})),
        ):
            with self.subTest(reason):
                h = self.home()
                ws = h.start()
                self.stops(h, ws, lambda: act(h), reason)

    def test_stop_listening_holds_for_the_rest_of_the_alert(self):
        h = self.home()
        h.start()
        h.live.stop_by_household(7)
        self.assertTrue(wait_for(lambda: h.live._session is None))
        self.assertFalse(h.live.available(7))
        h.ask()
        time.sleep(0.1)
        self.assertEqual(len(h.sockets), 1)

    def test_stops_when_the_screen_stops_confirming_or_the_server_goes_silent(self):
        import mteas.live_listen as module
        for name, reason in (("SCREEN_STALE_S", "screen_lost"), ("SERVER_SILENT_S", "lost")):
            with self.subTest(name):
                clock = Clock()
                h = self.home(clock=clock)
                ws = h.start()
                if reason == "screen_lost":
                    h.stop_confirming()
                clock.t += getattr(module, name) + 0.1
                self.assertTrue(wait_for(lambda: ws.closed))
                self.assertEqual(ws.notes()[-1]["reason"], reason)

    def test_hard_cap_counts_all_sessions_of_an_alert(self):
        clock = Clock()
        h = self.home(max_seconds=0.4, clock=clock)
        ws = h.start()
        clock.t += 0.5
        self.assertTrue(wait_for(lambda: ws.closed))
        self.assertEqual(ws.notes()[-1]["reason"], "time_limit")
        self.assertTrue(wait_for(lambda: h.live._session is None))
        self.assertFalse(h.live.available(7))

    def test_the_cap_is_five_minutes(self):
        self.assertEqual(self.home().live.max_seconds, 300)

    def test_an_old_server_or_no_network_is_silent(self):
        h = self.home()
        h.live.connect = lambda url: (_ for _ in ()).throw(OSError("404"))
        h.ask()
        self.assertTrue(wait_for(lambda: h.live._session is None and h.frames))
        self.assertIs(h.frames[-1]["on"], False)


class AudioTests(unittest.TestCase):
    def test_resampled_to_16k(self):
        r = Resampler(44100)
        out = b"".join(r.feed(bytes(2048)) for _ in range(431))     # ~20 s
        self.assertAlmostEqual(len(out) / 2 / 16000, 431 * 1024 / 44100, delta=0.01)

    def test_queue_is_bounded(self):
        from mteas.live_listen import _Session
        home = Home()
        self.addCleanup(home.close)
        live = home.live
        s = live._session = _Session(7, 16000)
        s.capturing = True
        live.feed(bytes(FRAME_BYTES * 50))
        self.assertEqual(len(s.frames), QUEUE_FRAMES)
        live._session = None

    def test_urls(self):
        self.assertEqual(websocket_url("http://127.0.0.1:8765"), "ws://127.0.0.1:8765/ws/listen/device")


class Tap:
    def __init__(self):
        self.on, self.blocks = True, 0

    def tapping(self):
        return self.on

    def feed(self, data):
        self.blocks += 1


class SharedMicrophoneTests(unittest.TestCase):
    def test_one_stream_shared_and_still_read_while_recognising(self):
        listener, system, stream, clock = make_listener(claps_at=(0.3, 1.0))
        tap = listener.audio_tap = Tap()
        inner, opened = listener.recognizer, []
        recognising, was_read = threading.Event(), threading.Event()

        def slow(frames, rate):
            recognising.set()
            was_read.wait(5)        # hold on until the microphone has been read meanwhile
            recognising.clear()
            return inner(frames, rate)

        listener.recognizer = slow
        listener.config.auto_calibrate_on_start = False
        listener.stream_factory = lambda: opened.append(1) or stream
        read = stream.read
        during = []

        def counting(n, exception_on_overflow=True):
            if recognising.is_set():
                during.append(1)
                was_read.set()
            if system.alert.is_active():
                listener._running = False
            return read(n, exception_on_overflow)

        stream.read = counting
        listener.run()
        self.assertEqual(len(opened), 1)
        self.assertGreater(tap.blocks, 40)
        self.assertTrue(during, "nothing was read while the recogniser ran")
        self.assertFalse(listener.has_stream)

    def test_the_announcement_does_not_break_a_trigger(self):
        listener, system, stream, clock = make_listener(claps_at=(0.3, 1.0))
        listener.audio_tap = Tap()

        class Speaking:                     # says the line in the middle of a window
            generation, busy = 0, False

            def speak(self, text, interrupt=True):
                pass

            def wait(self, timeout=15.0):
                pass

        voice = listener.voice = Speaking()
        read, calls = stream.read, []

        def interrupted(n, exception_on_overflow=True):
            calls.append(1)
            if len(calls) == 3:
                voice.generation += 1       # "A responder can hear you."
            return read(n, exception_on_overflow)

        stream.read = interrupted
        listener.run_cycle(stream)          # this window is dropped (own voice)
        self.assertEqual(system.state, "IDLE")
        listener.run_cycle(stream)          # the next one hears the keyword
        self.assertTrue(system.alert.is_active())


class NodeTests(unittest.TestCase):
    """The controls of a real node reach live listening at once."""

    def node(self):
        node, voice = make_node()
        node.cfg.live_listening = True
        stopped = []
        real = node.live.stop
        node.live.stop = lambda reason: (stopped.append(reason), real(reason))
        return node, stopped

    def test_controls(self):
        node, stopped = self.node()
        node.set_quiet(True)
        self.assertIn("quiet", stopped)
        node.cancel()
        self.assertIn("household", stopped)
        stopped.clear()
        node.false_alarm()
        self.assertIn("household", stopped)
        for status in ("sending", "resolved", "false_alarm", "cancelled"):
            stopped.clear()
            node._on_alert_change({"type": "alert", "status": status})
            self.assertEqual(stopped, ["closed"], status)

    def test_only_accepted_counts(self):
        node, _ = self.node()
        node.follower.begin("k")
        node.follower.delivered("k", None)
        node.follower._cur["event_id"] = 7
        self.assertFalse(node._accepted(7))
        node.follower.apply_status(node.follower._cur, {"status": "accepted", "responder_unit": "Police"})
        self.assertTrue(node._accepted(7))
        self.assertFalse(node._accepted(8))

    def test_settings_screen_turns_it_on_and_off(self):
        node, stopped = self.node()
        node.cfg.live_listening = False
        saved = []
        node.store.save = lambda path: saved.append(node.cfg.live_listening)
        bridge = UiBridge(node, config_path="unused.json")
        replies = []
        send = lambda **cfg: bridge.handle_message(
            json.dumps({"type": "set_config", "config": cfg}), replies.append)
        send(live_listening="true")
        self.assertIs(node.cfg.live_listening, False)
        send(live_listening=True)
        self.assertIs(node.cfg.live_listening, True)
        self.assertIs(bridge.config_msg()["config"]["live_listening"], True)
        node.button()                                   # a countdown is running
        send(live_listening=False)
        self.assertIs(node.cfg.live_listening, False)
        self.assertIn("setting_off", stopped)
        self.assertEqual(saved, [True, False])          # also kept after a restart
        node.cancel()
        node.drain()


if __name__ == "__main__":
    unittest.main()
