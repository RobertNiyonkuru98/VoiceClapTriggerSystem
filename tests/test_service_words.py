import unittest

from mteas.configuration import Configuration
from mteas.modifier_processor import ModifierProcessor


class ServiceWordsTest(unittest.TestCase):
    def test_police_reaches_police_with_old_and_new_profiles(self):
        old = {"categories": {"fire": ["fire"], "health": ["help"], "danger": ["attack"]}}
        for cfg in (Configuration(), Configuration.from_dict(old)):
            words = ModifierProcessor(cfg.categories)
            self.assertEqual(words.classify("police"), "danger")
            self.assertEqual(words.classify("ambulance"), "health")


if __name__ == "__main__":
    unittest.main()
