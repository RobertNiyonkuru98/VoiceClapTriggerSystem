"""Recorded voice lines: voices/<language>/<name>.wav (names: messages.VOICE_LINES).

Played with what the system already has (Windows winsound, Linux aplay).
Anything that goes wrong means "not played", and the caller uses computer speech.
"""
from __future__ import annotations

import logging
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Callable, Optional

from . import messages

log = logging.getLogger("mteas.voice")

_POLL_S = 0.05
_TAIL_S = 0.25      # winsound gives no "finished" signal: allow for its start-up delay


def voices_dir() -> Path:
    if getattr(sys, "frozen", False):                 # PyInstaller build
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "voices"


def languages() -> list:
    """The voice folders there are to choose from."""
    root = voices_dir()
    return sorted(p.name for p in root.iterdir() if p.is_dir()) if root.is_dir() else []


def find(language: str, text: str) -> Optional[Path]:
    """The recording for this line in this language, or None."""
    name = messages.voice_name(text) if language else None
    if not name:
        return None
    path = voices_dir() / language / f"{name}.wav"
    return path if path.is_file() else None


def duration(path: Path) -> float:
    """Seconds of audio. Raises if this is not a plain (PCM) WAV file with sound in it."""
    with wave.open(str(path), "rb") as w:
        seconds = w.getnframes() / w.getframerate()
    if seconds <= 0:
        raise ValueError("no sound in the file")
    return seconds


def play(path: Path, cut: Callable[[], bool]) -> bool:
    """Play to the end, or until `cut()` is true. False if it could not be played."""
    try:
        seconds = duration(path)
        if sys.platform == "win32":
            _play_windows(path, seconds, cut)
        else:
            _play_aplay(path, seconds, cut)
        return True
    except Exception as exc:
        log.warning("Could not play %s (%s: %s) - using computer speech",
                    path, type(exc).__name__, exc)
        return False


def _play_windows(path: Path, seconds: float, cut: Callable[[], bool]) -> None:
    import winsound
    winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    end = time.monotonic() + seconds + _TAIL_S
    while time.monotonic() < end:
        if cut():
            winsound.PlaySound(None, 0)               # stops the sound
            return
        time.sleep(_POLL_S)


def _play_aplay(path: Path, seconds: float, cut: Callable[[], bool]) -> None:
    proc = subprocess.Popen(["aplay", "-q", str(path)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + seconds + 5.0            # a stuck sound card must not block speech
    try:
        while proc.poll() is None:
            if cut():
                return
            if time.monotonic() >= end:
                raise TimeoutError("aplay did not finish")
            time.sleep(_POLL_S)
        if proc.returncode != 0:
            raise OSError(f"aplay exit code {proc.returncode}")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
