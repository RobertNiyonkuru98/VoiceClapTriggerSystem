import importlib.util
import os
import unittest
from unittest import mock

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "mic_check.py")
spec = importlib.util.spec_from_file_location("mic_check", PATH)
mic_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mic_check)


class MicCheckTests(unittest.TestCase):
    def test_bar_and_rms(self):
        self.assertEqual(mic_check.bar(0), "." * mic_check.BAR)
        self.assertEqual(mic_check.bar(2), "#" * mic_check.BAR)
        silent = b"\x00\x00" * 100
        self.assertEqual(mic_check.rms(silent), 0.0)
        loud = (3000).to_bytes(2, "little", signed=True) * 100
        self.assertAlmostEqual(mic_check.rms(loud), 3000.0)

    def test_missing_pyaudio_prints_help_and_exits_2(self):
        with mock.patch.dict("sys.modules", {"pyaudio": None}), \
                mock.patch("builtins.print") as pr:
            with self.assertRaises(SystemExit) as cm:
                mic_check.main(["--list"])
        self.assertEqual(cm.exception.code, 2)
        self.assertIn("pip install pyaudio", " ".join(str(c.args[0]) for c in pr.call_args_list))


if __name__ == "__main__":
    unittest.main()
