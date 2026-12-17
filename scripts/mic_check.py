#!/usr/bin/env python3
"""Microphone check for the MTEAS node (Windows / Linux / macOS). Needs only pyaudio.

    python scripts/mic_check.py              # list input devices, then ask which index to test
    python scripts/mic_check.py 1            # list, then show a live level bar for 5 s on device 1
    python scripts/mic_check.py --default    # test the system default input
    python scripts/mic_check.py --list       # only list
    python scripts/mic_check.py 1 --seconds 10

The index printed here is the same id the device screen's setup wizard shows and
that `set_config {"mic": "<id>"}` stores (mic_device_index). Speak or clap: the bar should move.
"""
from __future__ import annotations

import argparse
import array
import math
import sys
import time

RATE, BLOCK = 16000, 1024
BAR = 40
FULL_SCALE = 5000.0       # same scale as the device screen's meter (energy / 5000)


def pyaudio_or_exit():
    try:
        import pyaudio
        return pyaudio
    except ImportError:
        print("pyaudio is not installed.\n"
              "  Windows:  python -m pip install pyaudio        (a prebuilt wheel; if it fails, use Python 3.11/3.12 64-bit)\n"
              "  Linux:    sudo apt install portaudio19-dev && python -m pip install pyaudio\n"
              "  macOS:    brew install portaudio && python -m pip install pyaudio")
        sys.exit(2)


def input_devices(pa):
    out = []
    for i in range(pa.get_device_count()):
        info = pa.get_device_info_by_index(i)
        if info.get("maxInputChannels", 0) > 0:
            out.append((i, str(info.get("name", f"device {i}")), int(info.get("defaultSampleRate", 0))))
    return out


def rms(data: bytes) -> float:
    s = array.array("h")
    s.frombytes(data[: len(data) // 2 * 2])
    return math.sqrt(sum(x * x for x in s) / len(s)) if s else 0.0


def bar(value: float) -> str:
    v = min(1.0, max(0.0, value))
    n = round(v * BAR)
    return "#" * n + "." * (BAR - n)


def run_level(pyaudio, pa, index, seconds: float) -> int:
    kwargs = dict(format=pyaudio.paInt16, channels=1, rate=RATE, input=True, frames_per_buffer=BLOCK)
    if index is not None:
        kwargs["input_device_index"] = index
    try:
        stream = pa.open(**kwargs)
    except Exception as exc:
        print(f"Could not open the microphone: {exc}")
        print("  - Windows: Settings > Privacy & security > Microphone: allow microphone access and 'Let desktop apps access your microphone'.")
        print("  - Another program may be using it exclusively (close Teams/Zoom/OBS) or the index is not an input device.")
        print("  - Try another index from the list above, or --default.")
        return 1
    print(f"Listening for {seconds:g} s on {'system default' if index is None else f'index {index}'} - speak or clap.")
    peak, end, quiet = 0.0, time.time() + seconds, True
    try:
        while time.time() < end:
            v = rms(stream.read(BLOCK, exception_on_overflow=False)) / FULL_SCALE
            peak = max(peak, v)
            quiet = quiet and v < 0.01
            sys.stdout.write(f"\r[{bar(v)}] {v * 100:5.1f}%   peak {peak * 100:5.1f}%  ")
            sys.stdout.flush()
    finally:
        stream.stop_stream()
        stream.close()
    print()
    if peak < 0.005:
        print("RESULT: no signal at all. The device opens but is silent: check the Windows mute switch / input volume, "
              "the privacy setting above, or pick a different index.")
        return 1
    if quiet:
        print("RESULT: very quiet. Raise the input volume (Settings > System > Sound > Input) or move closer.")
        return 0
    print(f"RESULT: OK - the microphone hears sound (peak {peak * 100:.0f}% of the device screen's meter).")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="List microphones and show a live level bar.")
    ap.add_argument("index", nargs="?", type=int, help="device index to test (see the list)")
    ap.add_argument("--default", action="store_true", help="test the system default input")
    ap.add_argument("--list", action="store_true", help="only list the devices")
    ap.add_argument("--seconds", type=float, default=5.0)
    a = ap.parse_args(argv)
    pyaudio = pyaudio_or_exit()
    pa = pyaudio.PyAudio()
    try:
        devs = input_devices(pa)
        if not devs:
            print("No input devices found.\n"
                  "  - Plug in / enable a microphone (Windows: Settings > System > Sound > Input).\n"
                  "  - Windows: Settings > Privacy & security > Microphone must allow apps to use the microphone.\n"
                  "  - WSL has no audio devices: run the node with Windows Python instead.")
            return 1
        try:
            default = pa.get_default_input_device_info()["index"]
        except Exception:
            default = None
        print("Input devices (index  name  default-rate):")
        for i, name, rate in devs:
            print(f"  {i:>3}  {name}  ({rate} Hz){'   <- system default' if i == default else ''}")
        if a.list:
            return 0
        index = None if a.default else a.index
        if index is None and not a.default:
            try:
                raw = input("Index to test (Enter = system default): ").strip()
            except EOFError:
                raw = ""
            index = int(raw) if raw.isdigit() else None
        if index is not None and index not in [d[0] for d in devs]:
            print(f"Index {index} is not an input device. Pick one from the list.")
            return 1
        return run_level(pyaudio, pa, index, a.seconds)
    finally:
        pa.terminate()


if __name__ == "__main__":
    sys.exit(main())
