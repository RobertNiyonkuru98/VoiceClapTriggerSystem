import json
import os
import tempfile
import unittest

from mteas.configuration import Configuration, ConfigStore, DEFAULT_CATEGORIES


class TestConfiguration(unittest.TestCase):
    def test_defaults(self):
        c = Configuration()
        self.assertEqual(c.keyword, "help")
        self.assertEqual(c.clap_pattern, 2)
        self.assertEqual(c.categories, DEFAULT_CATEGORIES)

    def test_mic_device_index_defaults_to_system_default_and_roundtrips(self):
        self.assertIsNone(Configuration().mic_device_index)
        self.assertIsNone(Configuration.from_dict({"keyword": "x"}).mic_device_index)   # old config files
        self.assertEqual(Configuration.from_dict(Configuration(mic_device_index=4).to_dict()).mic_device_index, 4)

    def test_default_listener_stream_uses_configured_mic(self):
        from unittest import mock
        from mteas import listener as lmod
        seen = []
        with mock.patch.object(lmod, "PyAudioStream", lambda cfg, idx=None: seen.append(idx)):
            for idx in (None, 5):
                cfg = Configuration(mic_device_index=idx)
                lmod.Listener(cfg, mock.Mock(), mock.Mock()).stream_factory()
        self.assertEqual(seen, [None, 5])

    def test_roundtrip_dict(self):
        c = Configuration(keyword="emergency", countdown_seconds=15)
        c2 = Configuration.from_dict(c.to_dict())
        self.assertEqual(c2.keyword, "emergency")
        self.assertEqual(c2.countdown_seconds, 15)

    def test_configstore_save_load(self):
        tmp = os.path.join(tempfile.gettempdir(), "mteas_cfg_test.json")
        if os.path.exists(tmp):
            os.remove(tmp)
        store = ConfigStore.default()
        store.current.keyword = "sos"
        store.add_profile("night", Configuration(keyword="help", countdown_seconds=5))
        store.set_active("night")
        store.save(tmp)
        loaded = ConfigStore.load(tmp)
        self.assertEqual(loaded.active, "night")
        self.assertEqual(loaded.current.keyword, "help")
        self.assertEqual(loaded.profiles["default"].keyword, "sos")
        os.remove(tmp)

    def test_set_active_unknown_raises(self):
        store = ConfigStore.default()
        with self.assertRaises(KeyError):
            store.set_active("nope")


if __name__ == "__main__":
    unittest.main()
