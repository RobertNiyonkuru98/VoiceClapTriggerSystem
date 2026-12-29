"""Watch my home: the door while the household sleeps or is away."""
import json
import os
import tempfile
import unittest
from unittest import mock

from mteas import messages
from mteas.watch import GpioDoor, SimDoor, Watch
from pi.node import Node, open_door
from pi.ui_server import UiBridge
from mteas.configuration import ConfigStore
from tests.test_safety_loop import FakeClient, RecordingVoice, expire, wait_for


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Rig:
    """A watch with a demo door and a clock that is moved by hand."""

    def __init__(self, path=None, door=None, **kw):
        self.said, self.raised, self.frames = [], [], []
        self.clock = Clock()
        self.door = SimDoor() if door is None else door
        self.watch = Watch(self.door, path, lambda line, silent: self.said.append((line, silent)),
                           lambda mode, silent: self.raised.append((mode, silent)),
                           clock=self.clock, **kw)
        self.watch.on_change(self.frames.append)
        self.run()

    def run(self, seconds=0.0):
        self.clock.now += seconds
        self.watch.tick()
        self.watch.tick()           # a door reading counts when seen twice

    def set_door(self, value):
        self.door.set(value)
        self.run()

    @property
    def lines(self):
        return [line for line, _ in self.said]


class Rules(unittest.TestCase):
    def test_sleeping_door_opening_warns_then_raises_once(self):
        r = Rig()
        self.assertIsNone(r.watch.arm("sleeping"))
        self.assertEqual(r.watch.state, "armed")
        r.set_door("open")
        self.assertEqual((r.watch.state, r.watch.frame()["seconds_left"]), ("entry", 30))
        self.assertIn(messages.door_warning(30), r.lines)
        r.run(29)
        self.assertEqual(r.raised, [])
        r.run(1)
        self.assertEqual((r.watch.state, r.raised), ("alerted", [("sleeping", False)]))
        r.set_door("closed")
        r.set_door("open")          # nothing more until it is closed or turned off
        r.run(120)
        self.assertEqual(len(r.raised), 1)

    def test_turning_off_during_the_warning_raises_nothing(self):
        r = Rig()
        r.watch.arm("sleeping")
        r.set_door("open")
        self.assertIsNone(r.watch.disarm())
        r.run(100)
        self.assertEqual((r.watch.state, r.raised), ("off", []))

    def test_away_gives_time_to_leave(self):
        r = Rig()
        r.watch.arm("away", silent=True)        # silent is for sleeping only
        self.assertEqual((r.watch.state, r.watch.silent), ("arming", False))
        r.set_door("open")
        r.run(20)
        r.set_door("closed")
        r.run(25)
        self.assertEqual((r.watch.state, r.raised), ("armed", []))
        self.assertEqual(r.lines[-1], messages.WATCH_AWAY)

    def test_away_with_the_door_left_open_is_watched_only_once_closed(self):
        r = Rig()
        r.watch.arm("away")
        r.set_door("open")
        r.run(60)
        self.assertEqual(r.lines[-1], messages.WATCH_NOT_CLOSED)
        r.run(120)
        self.assertEqual(r.raised, [])
        r.set_door("closed")
        r.set_door("open")
        self.assertEqual(r.watch.state, "entry")

    def test_silent_sleeping_is_marked_silent(self):
        r = Rig()
        r.watch.arm("sleeping", silent=True)
        r.said.clear()
        r.set_door("open")
        r.run(31)
        self.assertTrue(r.said and all(silent for _, silent in r.said))
        self.assertEqual(r.raised, [("sleeping", True)])

    def test_not_turned_on_with_the_door_open_broken_or_missing(self):
        for value, line in (("open", messages.WATCH_CLOSE_DOOR), ("fault", messages.WATCH_FAULT)):
            r = Rig()
            r.set_door(value)
            self.assertEqual(r.watch.arm("sleeping"), line)
            self.assertEqual(r.watch.state, "off")
        r = Rig()
        r.watch.sensor = None
        r.watch.door = "none"
        self.assertIn("no door sensor", r.watch.arm("away"))
        self.assertIn("Choose", r.watch.arm("holiday"))

    def test_one_odd_reading_is_contact_bounce(self):
        r = Rig()
        r.watch.arm("sleeping")
        r.door.set("open")
        r.watch.tick()
        r.door.set("closed")
        r.run()
        self.assertEqual(r.watch.state, "armed")

    def test_a_broken_sensor_is_said_and_a_later_opening_still_counts(self):
        r = Rig()
        r.watch.arm("sleeping")
        r.set_door("fault")
        r.run(60)
        self.assertEqual((r.watch.state, r.watch.frame()["door"], r.raised), ("armed", "fault", []))
        self.assertIn(messages.WATCH_FAULT, r.lines)
        r.set_door("open")
        self.assertEqual(r.watch.state, "entry")

    def test_spoken_lines_can_be_recorded(self):
        for line in (messages.WATCH_SLEEPING, messages.WATCH_AWAY, messages.door_warning(12)):
            self.assertIsNotNone(messages.voice_name(line), line)


class Pin(unittest.TestCase):
    def test_pin_is_needed_and_guessing_is_slowed(self):
        r = Rig()
        self.assertIsNone(r.watch.set_pin("2468"))
        r.watch.arm("sleeping")
        self.assertEqual(r.watch.set_pin("1111", "2468"), "Turn off the watch first.")
        for wrong in (None, "0000", "24680", "1111", "1112"):
            self.assertEqual(r.watch.disarm(wrong), "Wrong PIN.")
        self.assertIn("Too many", r.watch.disarm("2468"))
        r.run(31)
        self.assertIsNone(r.watch.disarm("2468"))

    def test_choosing_changing_and_removing(self):
        r = Rig()
        self.assertEqual(r.watch.set_pin("12a4"), "A PIN is 4 numbers.")
        self.assertIsNone(r.watch.set_pin("1234"))
        self.assertEqual(r.watch.set_pin("5678"), "Wrong PIN.")
        self.assertIsNone(r.watch.set_pin("5678", "1234"))
        self.assertIsNone(r.watch.set_pin("", "5678"))
        self.assertFalse(r.watch.pin_set)


class Restart(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "watch.json")

    def test_stays_on_with_its_pin_and_the_pin_is_not_stored(self):
        r = Rig(self.path)
        r.watch.set_pin("2468")
        r.watch.arm("sleeping", silent=True)
        with open(self.path) as f:
            self.assertNotIn("2468", f.read())
        again = Rig(self.path)
        self.assertEqual((again.watch.state, again.watch.mode, again.watch.silent, again.watch.pin_set),
                         ("armed", "sleeping", True, True))
        self.assertEqual(again.watch.disarm(), "Wrong PIN.")

    def test_a_restart_never_raises_an_alert(self):
        for door in ("closed", "open"):
            with self.subTest(door):
                r = Rig(self.path)
                r.watch.disarm()
                r.watch.arm("away")
                again = Rig(self.path, door=SimDoor(door))
                again.run(600)
                self.assertEqual((again.watch.state, again.raised), ("armed", []))

    def test_restart_during_the_warning_drops_it_and_says_so(self):
        r = Rig(self.path)
        r.watch.arm("sleeping")
        r.set_door("open")
        again = Rig(self.path, door=SimDoor("open"))
        again.run(600)
        self.assertEqual((again.watch.state, again.raised, again.watch.notice),
                         ("armed", [], "interrupted"))
        self.assertIn(messages.WATCH_INTERRUPTED, again.lines)

    def test_after_an_alert_a_restart_does_not_raise_it_again(self):
        r = Rig(self.path)
        r.watch.arm("sleeping")
        r.set_door("open")
        r.run(31)
        again = Rig(self.path)
        again.set_door("open")
        again.run(600)
        self.assertEqual((again.watch.state, again.raised), ("alerted", []))

    def test_unreadable_file_is_off_and_says_so(self):
        with open(self.path, "w") as f:
            f.write("{broken")
        r = Rig(self.path)
        self.assertEqual((r.watch.state, r.watch.notice), ("off", "lost"))
        self.assertIn(messages.WATCH_LOST, r.lines)


class Wiring(unittest.TestCase):
    def pin(self, value):
        return mock.Mock(value=value)

    def test_reed_switch_on_one_pin(self):
        self.assertEqual(GpioDoor(self.pin(1)).read(), "closed")
        self.assertEqual(GpioDoor(self.pin(0)).read(), "open")     # also a cut wire

    def test_three_wire_switch_shows_a_cut_or_shorted_wire(self):
        cases = {(1, 0): "closed", (0, 1): "open", (0, 0): "fault", (1, 1): "fault"}
        for (contact, check), want in cases.items():
            self.assertEqual(GpioDoor(self.pin(contact), self.pin(check)).read(), want)

    def test_demo_door_only_when_asked(self):
        self.assertIsNone(open_door(None, None, False))
        self.assertTrue(open_door(None, None, True).simulated)


def make_node(client=None):
    voice, door = RecordingVoice(), SimDoor()
    log_path = os.path.join(tempfile.mkdtemp(), "events.log")
    node = Node(ConfigStore.default(), client or FakeClient(), voice, log_path, door=door)
    node.watch.clock = clock = Clock()
    return node, voice, door, clock


def open_the_door(node, door):
    door.set("open")
    node.watch.tick()
    node.watch.tick()


class OnTheDevice(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.node, self.voice, self.door, self.clock = make_node(self.client)
        self.frames = []
        self.node.follower.on_change(self.frames.append)
        self.addCleanup(self.node.stop_event.set)
        self.node.watch.tick()

    def raise_alert(self, mode="sleeping", silent=False):
        self.assertIsNone(self.node.arm_watch(mode, silent))
        if mode == "away":
            self.clock.now += 46
            self.node.watch.tick()
        open_the_door(self.node, self.door)
        self.clock.now += 31
        self.node.watch.tick()
        self.node.drain()

    def test_the_alert_goes_to_police_and_says_it_came_from_the_door(self):
        self.raise_alert("away")
        self.assertEqual(len(self.client.sent), 1)
        sent = self.client.sent[0]
        self.assertEqual((sent["keyword"], sent["category"], sent["outcome"]),
                         ("door:away", "police", "activated"))
        self.assertIn("Door opened while watched", sent["dispatch_text"])
        self.assertEqual(self.frames[-1]["source"], "door")

    def test_stop_turns_it_off_without_a_pin_and_not_with_one(self):
        self.node.arm_watch("sleeping")
        open_the_door(self.node, self.door)
        self.node.cancel()
        self.assertEqual(self.node.watch.state, "off")
        self.door.set("closed")
        self.node.watch.tick()
        self.node.watch.tick()
        self.node.watch.set_pin("1234")
        self.node.arm_watch("sleeping")
        open_the_door(self.node, self.door)
        self.node.cancel()
        self.assertEqual(self.node.watch.state, "entry")
        self.assertEqual(self.client.sent, [])

    def test_stop_on_a_help_countdown_does_not_touch_the_watch(self):
        self.node.arm_watch("sleeping")
        open_the_door(self.node, self.door)
        self.node.button()
        self.node.cancel()
        self.assertEqual(self.node.watch.state, "entry")

    def test_with_a_pin_the_alert_cannot_be_called_off_while_watching(self):
        self.node.watch.set_pin("1234")
        self.raise_alert()
        self.assertFalse(self.node.false_alarm())
        self.node.watch.disarm("1234")
        self.assertTrue(self.node.false_alarm())

    def test_watched_again_after_the_alert_is_closed(self):
        self.raise_alert()
        self.node._on_alert_change({"type": "alert", "status": "false_alarm", "source": "door"})
        self.assertEqual(self.node.watch.state, "armed")

    def test_a_persons_alert_stays_on_the_screen(self):
        self.node.button()
        expire(self.node)
        self.node.drain()
        self.raise_alert()
        self.assertEqual(len(self.client.sent), 2)
        self.assertNotIn("source", self.node.follower.snapshot())

    def test_silent_sleeping_makes_no_sound(self):
        self.node.arm_watch("sleeping", True)
        self.voice.lines.clear()
        open_the_door(self.node, self.door)
        self.clock.now += 31
        self.node.watch.tick()
        self.node.drain()
        self.assertEqual(self.voice.lines, [])
        self.assertTrue(self.node.quiet)

    def test_quiet_setting_still_warns_at_the_door(self):
        self.node.cfg.quiet_alerts = True
        self.node.arm_watch("sleeping")
        open_the_door(self.node, self.door)
        self.assertIn(messages.door_warning(30), self.voice.lines)

    def test_no_questions_after_a_door_alert(self):
        with mock.patch.object(self.node.conversation, "_talk") as talk:
            self.raise_alert()
            self.assertTrue(wait_for(lambda: self.node.follower.snapshot()["status"] == "sent"))
        talk.assert_not_called()

    def test_practice_and_the_watch_do_not_mix(self):
        self.node.arm_watch("sleeping")
        self.assertFalse(self.node.start_practice())
        self.node.watch.disarm()
        self.assertTrue(self.node.start_practice())
        self.assertEqual(self.node.arm_watch("sleeping"), "End practice first.")
        self.node.end_practice()

    def test_shutdown_during_the_warning_sends_nothing(self):
        self.node.arm_watch("sleeping")
        open_the_door(self.node, self.door)
        self.assertFalse(self.node.flush_pending_alert())
        self.assertEqual(self.client.sent, [])


class Screen(unittest.TestCase):
    def setUp(self):
        self.node, _, self.door, _ = make_node()
        self.node.watch.tick()
        self.bridge = UiBridge(self.node)
        self.bridge._bg = lambda fn, *args: fn(*args)
        self.node.watch.on_change(self.bridge._on_watch)
        self.published, self.replies = [], []
        self.bridge.add_sink(self.published.append)

    def send(self, **msg):
        self.replies.clear()
        self.bridge.handle_message(json.dumps(msg), self.replies.append)

    def test_commands_and_frames(self):
        self.send(type="watch_arm", mode="sleeping")
        self.assertEqual(self.replies, [{"type": "watch_result", "ok": True, "error": None}])
        frame = [m for m in self.published if m["type"] == "watch"][-1]
        self.assertEqual((frame["state"], frame["simulated"], frame["pin"]), ("armed", True, False))
        self.send(type="sim_door", door="open")
        self.node.watch.tick()
        self.node.watch.tick()
        self.assertEqual(self.node.watch.state, "entry")
        self.send(type="watch_disarm")
        self.assertEqual(self.node.watch.state, "off")

    def test_a_real_sensor_cannot_be_driven_from_the_screen(self):
        self.node.watch.sensor = GpioDoor(mock.Mock(value=1))
        self.send(type="sim_door", door="open")
        self.assertEqual(self.replies[-1]["kind"], "error")

    def test_alert_settings_are_locked_while_watching(self):
        self.send(type="watch_arm", mode="sleeping")
        for change in ({"backend_url": "http://example.com"}, {"device_token": "x"},
                       {"watch_entry_seconds": 120}):
            self.send(type="set_config", config=change)
            self.assertEqual(self.replies[-1]["kind"], "error", change)
        self.send(type="set_config", config={"quiet_alerts": True})
        self.assertTrue(self.node.cfg.quiet_alerts)

    def test_trusted_people_are_locked_with_a_pin(self):
        self.node.watch.set_pin("1234")
        self.send(type="watch_arm", mode="sleeping")
        self.send(type="people_remove", id=1)
        self.assertFalse(self.replies[-1]["ok"])


if __name__ == "__main__":
    unittest.main()
