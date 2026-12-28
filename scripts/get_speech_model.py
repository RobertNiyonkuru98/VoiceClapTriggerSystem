#!/usr/bin/env python3
"""Download the offline English speech model for MTEAS (about 40 MB, once).

    python scripts/get_speech_model.py

Fetches the official Vosk zip, checks it against a pinned SHA-256 and unpacks it
into models/ (git-ignored). Standard library only. Nothing is uploaded.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import stat
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

NAME = "vosk-model-small-en-us-0.15"
URL = f"https://alphacephei.com/vosk/models/{NAME}.zip"
# Matches the checksum the Arch User Repository pins for the same file.
SHA256 = "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498"
MAX_DOWNLOAD = 60 * 1024 * 1024
MAX_UNPACKED = 200 * 1024 * 1024
ROOT = Path(__file__).resolve().parent.parent


def download(url: str, target: Path) -> None:
    digest, size = hashlib.sha256(), 0
    with urllib.request.urlopen(url, timeout=60) as response, open(target, "wb") as out:
        while True:
            chunk = response.read(1 << 16)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_DOWNLOAD:
                raise SystemExit("Download is far bigger than expected - stopped.")
            digest.update(chunk)
            out.write(chunk)
            sys.stdout.write(f"\r{size / 1e6:6.1f} MB")
            sys.stdout.flush()
    print()
    if digest.hexdigest() != SHA256:
        raise SystemExit(f"Checksum mismatch (got {digest.hexdigest()}). Nothing was installed.")


def extract(archive: Path, into: Path) -> None:
    """Unpack, refusing anything that would land outside `into`/NAME."""
    with zipfile.ZipFile(archive) as z:
        total = 0
        for info in z.infolist():
            parts = info.filename.rstrip("/").split("/")
            if (parts[0] != NAME or "\\" in info.filename or ":" in info.filename
                    or any(p in ("", ".", "..") for p in parts)
                    or stat.S_ISLNK(info.external_attr >> 16)):
                raise SystemExit(f"Unsafe entry in the archive: {info.filename!r}")
            total += info.file_size
        if total > MAX_UNPACKED:
            raise SystemExit("The archive unpacks to far more than expected - stopped.")
        z.extractall(into)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Download the offline speech model.")
    ap.add_argument("--dest", type=Path, default=ROOT / "models", help="default: models/")
    args = ap.parse_args(argv)
    final = args.dest / NAME
    if (final / "am" / "final.mdl").is_file():
        print(f"Already installed: {final}")
        return 0
    args.dest.mkdir(parents=True, exist_ok=True)
    # work next to the destination so the last step is one rename
    with tempfile.TemporaryDirectory(dir=args.dest) as tmp:
        archive = Path(tmp) / "model.zip"
        print(f"Downloading {URL}")
        download(URL, archive)
        unpacked = Path(tmp) / "unpacked"
        unpacked.mkdir()
        extract(archive, unpacked)
        shutil.rmtree(final, ignore_errors=True)      # a half-installed earlier copy
        (unpacked / NAME).rename(final)
    print(f"Installed: {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
