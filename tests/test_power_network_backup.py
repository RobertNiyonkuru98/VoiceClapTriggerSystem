"""Connection and power warnings, and the backup text for an alert that can not get through."""
import json
import os
import stat
import tempfile
import time
import unittest
import urllib.request
from unittest import mock

from mteas import messages
from mteas.backend_client import BackendClient
from mteas.backup import BackupSms, SimulatedGsmModem, message
from mteas.configuration import ConfigStore
from mteas.connection import ConnectionWatch
from mteas.power import GpioPower, PowerMonitor, SimPower
from pi.node import Node, open_power

PEOPLE = [{"id": 1, "name": "Marie", "phone": "+250700000001", "relation": "neighbour"},
          {"id": 2, "name": "Jean", "phone": "+250700000002", "relation": "son"}]


def until(check, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.01)
    return False


class Speaker:
    def __init__(self):
        self.lines = []

    def speak(self, text, interrupt=True):
        self.lines.append(text)

    def wait(self, timeout=0):
        pass

    def stop(self):
        pass


class Answer:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class Server:
    """urlopen that records dispatches and can be switched off."""
    def __init__(self):
        self.up, self.alerts, self.beats = True, {}, []

    def __call__(self, req, timeout=None):
        if not self.up:
            raise OSError("no route")
        body = json.loads(req.data) if req.data else {}
        url = req.full_url
        if url.endswith("/api/dispatch"):
            self.alerts.setdefault(body["client_event_id"], body)     # as the server dedupes
            return Answer({"id": len(self.alerts)})
        if url.endswith("/heartbeat"):
            self.beats.append(body)
            return Answer({})
        if url.endswith("/me"):
            return Answer({"household_name": "Uwase home"})
        if url.endswith("/devices/people"):
            return Answer({"people": PEOPLE})
        raise OSError("unused")


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = Server()
        patch = mock.patch.object(urllib.request, "urlopen", self.server)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.tmp.cleanup)
        self.speaker, self.modem, self.power = Speaker(), SimulatedGsmModem(), SimPower()
        client = BackendClient("http://server", "tok", spool_path=self.path("spool"),
                               retries=1, sleep=lambda s: None)
        self.node = Node(ConfigStore.default(), client, self.speaker, self.path("log"),
                         power=self.power, contacts_path=self.path("contacts"), modem=self.modem)
        self.addCleanup(self.node.stop_event.set)
        self.frames = []
        self.node.status_sinks.append(self.frames.append)
        self.node.follower.on_change(self.frames.append)

    def path(self, name):
        return os.path.join(self.tmp.name, name)

    def alert(self, key="a1", **extra):
        self.node.follower.begin(key)
        self.node._post({"keyword": "help", "category": "police", "outcome": "activated",
                         "client_event_id": key, **extra})
        self.node.drain()

    def said(self, line):
        return until(lambda: line in self.speaker.lines)


class Connection(Case):
    def test_one_missed_beat_is_not_a_loss(self):
        watch = ConnectionWatch()
        watch.report(True)
        watch.report(False)
        self.assertEqual(watch.status, "ok")
        watch.report(False)
        self.assertEqual(watch.status, "lost")

    def test_loss_and_return_are_each_said_once(self):
        self.node.beat()
        self.assertNotIn(messages.CONNECTION_BACK, self.speaker.lines)     # first contact is no news
        self.server.up = False
        for _ in range(4):
            self.node.beat()
        self.assertTrue(self.said(messages.CONNECTION_LOST))
        self.server.up = True
        self.node.beat()
        self.node.beat()
        self.assertTrue(self.said(messages.CONNECTION_BACK))
        self.assertEqual(self.speaker.lines.count(messages.CONNECTION_LOST), 1)
        self.assertEqual(self.speaker.lines.count(messages.CONNECTION_BACK), 1)
        self.assertEqual([f["status"] for f in self.frames if f["type"] == "connection"],
                         ["ok", "lost", "ok"])

    def test_demo_cut_needs_the_demo_switch(self):
        self.assertFalse(self.node.set_network_cut(True))
        self.node.sim_network = True
        self.assertTrue(self.node.set_network_cut(True))
        self.assertFalse(self.node.client.heartbeat()[0])


class Power(Case):
    def test_states_are_said_and_sent_with_the_heartbeat(self):
        self.node.power.tick(hold=1)
        for state, line in (("battery", messages.ON_BATTERY), ("battery_low", messages.BATTERY_LOW),
                            ("mains", messages.POWER_BACK)):
            self.power.set(state)
            self.node.power.tick(hold=1)
            self.assertTrue(self.said(line), line)
            self.node.beat()
            self.assertEqual(self.server.beats[-1]["power"], state)

    def test_a_flicker_is_ignored(self):
        monitor = PowerMonitor(self.power)
        monitor.tick(); monitor.tick()
        self.power.set("battery")
        monitor.tick()
        self.power.set("mains")
        monitor.tick(); monitor.tick()
        self.assertEqual(monitor.state, "mains")

    def test_ups_pins(self):
        class Pin:
            value = 1
        mains, low = Pin(), Pin()
        source = GpioPower(mains, low)
        self.assertEqual(source.read(), "mains")
        mains.value = 0
        self.assertEqual(source.read(), "battery")
        low.value = 0
        self.assertEqual(source.read(), "battery_low")

    def test_no_sensor_says_nothing(self):
        self.assertIsNone(open_power(None, None, False))
        self.assertFalse(PowerMonitor(None).fitted)


class Backup(Case):
    def test_numbers_are_copied_while_the_server_is_there_and_kept(self):
        self.node.beat()
        self.assertEqual([p["name"] for p in self.node.backup.contacts()], ["Marie", "Jean"])
        self.assertEqual(stat.S_IMODE(os.stat(self.path("contacts")).st_mode), 0o600)
        again = BackupSms(self.modem, self.path("contacts"), token=lambda: "tok")
        self.assertEqual(len(again.contacts()), 2)          # after a restart, offline
        other = BackupSms(self.modem, self.path("contacts"), token=lambda: "another home")
        self.assertEqual(other.contacts(), [])

    def test_alert_that_can_not_get_through_texts_each_contact_once(self):
        self.node.beat()
        self.server.up = False
        self.alert()
        self.assertEqual([m["to"] for m in self.modem.outbox], ["+250700000001", "+250700000002"])
        text = self.modem.outbox[0]["text"]
        self.assertIn("Uwase home", text)
        self.assertIn("could not reach", text)
        frame = self.frames[-1]
        self.assertEqual((frame["status"], frame["backup"]["status"]), ("queued", "sent"))
        self.assertNotIn("+250700000001", json.dumps(frame))        # masked on the screen
        self.assertIn(messages.BACKUP_DEMO, self.speaker.lines)
        self.assertNotIn(messages.BACKUP_SENT, self.speaker.lines)  # never claim a real text
        self.assertIsNone(self.node.backup.alert("a1", "police"))

    def test_internet_returns_one_alert_and_no_second_text(self):
        self.node.beat()
        self.server.up = False
        self.alert()
        self.node.beat(); self.node.beat()
        self.server.up = True
        self.node.beat()                                    # restored: the spool is sent at once
        self.assertTrue(until(lambda: self.node.client.pending() == 0 and self.server.alerts))
        self.node._flush_now()
        self.assertEqual(list(self.server.alerts), ["a1"])
        self.assertEqual(len(self.modem.outbox), 2)

    def test_delivered_cancelled_and_practice_send_no_text(self):
        self.node.beat()
        self.alert()
        self.server.up = False
        self.node._post({"keyword": "help", "outcome": "cancelled"})
        self.node.drain()
        self.node.follower._cur = None
        self.node.start_practice()
        self.node.button()
        while self.node.system.alert.is_active():
            self.node.system.tick_countdown()
        self.node.drain()
        self.assertEqual(list(self.modem.outbox), [])

    def test_a_modem_that_fails_is_said_as_failed(self):
        self.node.beat()
        self.modem.send = mock.Mock(side_effect=OSError("no signal"))
        self.server.up = False
        self.alert()
        self.assertEqual(self.frames[-1]["backup"]["status"], "failed")
        self.assertIn(messages.BACKUP_FAILED, self.speaker.lines)

    def test_no_contacts_is_said(self):
        self.server.up = False
        self.alert()
        self.assertEqual(self.frames[-1]["backup"]["status"], "no_contacts")
        self.assertEqual(self.speaker.lines[-1], messages.QUEUED)     # nothing about a text

    def test_door_alert_does_not_read_as_a_person(self):
        from datetime import datetime
        self.assertIn("a sensor, not a person", message("Home", "police", True, datetime.now()))


if __name__ == "__main__":
    unittest.main()
