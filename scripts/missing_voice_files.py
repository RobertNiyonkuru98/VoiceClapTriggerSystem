#!/usr/bin/env python3
"""List the recordings a voice language still needs.

    python scripts/missing_voice_files.py rw

Exit code 0 if voices/<language>/ has a playable WAV for every line, else 1.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mteas import messages, recorded  # noqa: E402


def missing(folder: Path):
    """(file name, English line, problem) for every recording that can not be played."""
    out = []
    for name, english in messages.VOICE_LINES.items():
        path = folder / f"{name}.wav"
        if not path.is_file():
            out.append((path.name, english, "missing"))
            continue
        try:
            recorded.duration(path)
        except Exception:
            out.append((path.name, english, "not a playable WAV"))
    return out


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python scripts/missing_voice_files.py <language>", file=sys.stderr)
        return 2
    folder = recorded.voices_dir() / args[0]
    rows = missing(folder)
    for file, english, problem in rows:
        print(f"{file:30} {problem:20} {english}")
    total = len(messages.VOICE_LINES)
    print(f"{total - len(rows)} of {total} recordings ready in {folder}")
    return 1 if rows else 0


if __name__ == "__main__":
    sys.exit(main())
