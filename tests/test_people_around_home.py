"""The device's side of "people around the home": said once, shown, never official."""
import json
import unittest
from unittest import mock

from mteas import messages
from mteas.followup import AlertFollower
from pi.ui_server import UiBridge


class FollowerTests(unittest.TestCase):
    def setUp(self):
        self.said, self.frames = [], []
        self.follower = AlertFollower(object(), lambda text, interrupt=True: self.said.append(text))
        self.follower.on_change(self.frames.append)
        self.follower.begin("k")
        self.follower.delivered("k", 7)
        self.alert = self.follower._cur
        self.said.clear()

    def reply(self, going, status="sent", told=2):
        self.follower.apply_status(self.alert, {"id": 7, "status": status, "people":
                                                {"told": told, "simulated": True, "going": going}})

    def test_each_going_is_said_once_and_the_status_does_not_change(self):
        self.reply([])
        self.assertEqual(self.said, [])
        self.assertEqual(self.frames[-1]["people"]["told"], 2)
        grace = {"id": 1, "name": "Grace", "kind": "trusted"}
        jean = {"id": 2, "name": "Jean", "kind": "volunteer"}
        self.reply([grace])
        self.reply([grace])
        self.reply([grace, jean])
        self.reply([jean])
        self.reply([grace, jean])          # "can't", then "going" again: not repeated
        self.assertEqual(self.said, [messages.person_going("Grace", "trusted"),
                                     messages.person_going("Jean", "volunteer")])
        self.assertEqual(self.frames[-1]["status"], "sent")

    def test_the_words_never_claim_official_help(self):
        for kind in ("trusted", "volunteer"):
            line = messages.person_going("Grace", kind)
            self.assertIn("not an official responder", line)
            self.assertNotIn("Help is", line)
            self.assertIsNotNone(messages.voice_name(line))

    def test_no_one_messaged_means_nothing_extra(self):
        self.follower.apply_status(self.alert, {"id": 7, "status": "sent"})
        self.assertNotIn("people", self.frames[-1])


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.client = mock.Mock()
        self.client.household_people.return_value = ({"people": [], "cap": 5}, None)
        node = mock.Mock(client=self.client)
        self.bridge = UiBridge(node)
        self.bridge._bg = lambda fn, *args: fn(*args)
        self.replies = []

    def send(self, **msg):
        self.bridge.handle_message(json.dumps(msg), self.replies.append)
        return self.replies[-1]

    def test_commands_reach_the_server_with_the_devices_own_token(self):
        self.assertEqual(self.send(type="people"), {"type": "people", "ok": True, "error": None,
                                                    "people": [], "cap": 5})
        self.send(type="people_add", person={"name": "G", "phone": "1", "relation": "x", "household_id": 9})
        self.client.household_people.assert_called_with(
            "POST", "", {"name": "G", "phone": "1", "relation": "x", "share_address": None})
        self.send(type="people_remove", id=3)
        self.client.household_people.assert_called_with("DELETE", "/3", None)
        self.send(type="people_settings", sector="Gasabo, Remera", owner_name="x")
        self.client.household_people.assert_called_with("PATCH", "/settings", {"sector": "Gasabo, Remera"})

    def test_bad_frames_go_nowhere(self):
        for msg in ({"type": "people_add"}, {"type": "people_remove", "id": "../../admin"},
                    {"type": "people_remove", "id": True}):
            self.assertEqual(self.send(**msg)["kind"], "error")
        self.client.household_people.assert_not_called()


if __name__ == "__main__":
    unittest.main()
