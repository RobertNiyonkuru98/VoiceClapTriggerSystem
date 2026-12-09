"""The C firmware core must agree with the Python detector it was ported from.

Builds firmware/core/mteas_core.c into a shared library with gcc and compares it
with mteas/clap_detector.py on random inputs. Skipped when gcc is unavailable.
"""
import array
import ctypes
import os
import random
import shutil
import subprocess
import tempfile
import unittest

from mteas.clap_detector import block_energy, detect_claps, suggest_threshold

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(ROOT, "firmware", "core", "mteas_core.c")
BS = 0.032


def _f32(x):
    return array.array("f", [x])[0]


@unittest.skipUnless(shutil.which("gcc"), "gcc not installed")
class FirmwareParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        so = os.path.join(cls.tmp, "libmteas_core.so")
        subprocess.run(["gcc", "-std=c99", "-O1", "-fPIC", "-shared", CORE, "-o", so], check=True)
        lib = ctypes.CDLL(so)
        fp = ctypes.POINTER(ctypes.c_float)
        lib.mc_detect_claps.argtypes = [fp, ctypes.c_size_t, ctypes.c_float, ctypes.c_float,
                                        ctypes.c_float, fp, ctypes.c_size_t]
        lib.mc_detect_claps.restype = ctypes.c_int
        lib.mc_suggest_threshold.argtypes = [fp, ctypes.c_size_t]
        lib.mc_suggest_threshold.restype = ctypes.c_int
        lib.mc_block_energy.argtypes = [ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t]
        lib.mc_block_energy.restype = ctypes.c_float
        cls.lib = lib

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @staticmethod
    def _series(rng):
        n = rng.randint(30, 200)
        e = [_f32(rng.uniform(0, 250)) for _ in range(n)]          # ambient noise
        for _ in range(rng.randint(0, 6)):                        # bursts of 1-5 blocks
            at, width, amp = rng.randrange(n), rng.randint(1, 5), rng.uniform(1500, 12000)
            for i in range(at, min(n, at + width)):
                e[i] = _f32(amp * rng.uniform(0.6, 1.0))
        return e

    def test_detect_claps_matches_python(self):
        rng = random.Random(1234)
        for trial in range(500):
            e = self._series(rng)
            thr = _f32(rng.uniform(300, 3000))
            py_n, py_t = detect_claps(e, BS, thr, 0.25)
            arr = (ctypes.c_float * len(e))(*e)
            times = (ctypes.c_float * 64)()
            c_n = self.lib.mc_detect_claps(arr, len(e), BS, thr, 0.25, times, 64)
            self.assertEqual(c_n, py_n, f"trial {trial}: count differs (thr={thr})")
            for a, b in zip(py_t, times):
                self.assertAlmostEqual(a, b, delta=2e-3)

    def test_suggest_threshold_matches_python(self):
        rng = random.Random(99)
        for _ in range(300):
            amb = [_f32(rng.uniform(0, rng.choice([20, 150, 600, 2000]))) for _ in range(rng.randint(5, 60))]
            arr = (ctypes.c_float * len(amb))(*amb)
            self.assertAlmostEqual(self.lib.mc_suggest_threshold(arr, len(amb)),
                                   suggest_threshold(amb), delta=1)       # float vs double truncation

    def test_block_energy_matches_python(self):
        rng = random.Random(7)
        for _ in range(200):
            n = rng.choice([1, 16, 512, 1024])
            pcm = array.array("h", [rng.randint(-32768, 32767) for _ in range(n)])
            arr = (ctypes.c_int16 * n)(*pcm)
            self.assertAlmostEqual(self.lib.mc_block_energy(arr, n), block_energy(pcm.tobytes()),
                                   delta=max(0.01, 1e-5 * 32768))


if __name__ == "__main__":
    unittest.main()
