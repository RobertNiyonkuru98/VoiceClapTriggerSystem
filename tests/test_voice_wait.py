import queue
import time
import unittest

from mteas.voice import Voice


class VoiceWaitTest(unittest.TestCase):
    def test_wait_gives_up_when_speech_engine_is_stuck(self):
        v = Voice.__new__(Voice)
        v._q = queue.Queue()
        v._q.put("never finished")
        start = time.monotonic()
        v.wait(timeout=0.2)
        self.assertLess(time.monotonic() - start, 2.0)


if __name__ == "__main__":
    unittest.main()
