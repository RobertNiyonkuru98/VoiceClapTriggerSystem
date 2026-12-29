"""Select CC0 / CC BY clips from FSD50K, download them and write manifest.csv.

Usage: python -I fetch.py DATA_DIR MANIFEST_CSV
DATA_DIR must be outside the repository: no audio is committed.
"""
import csv
import hashlib
import json
import random
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = ("https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/"
        "ccf1acaff12f3f4a4c10052dddafbb6d22152c9b")
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/audio_classifier/"
             "yamnet/float32/1/yamnet.tflite")
MODEL_SHA256 = "4d8b4a53282dc83ef04e3e7dbc4fbc98082e34e44ed798e16c3a0cdd4c584faf"
SEED = 2026
MAX_PER_GROUP = 150
MAX_PER_UPLOADER = 5  # per group, so one recordist cannot dominate

# group -> (kind, FSD50K labels, uploader tags)
GROUPS = {
    "screaming": ("distress", {"Screaming"}, set()),
    "shouting": ("distress", {"Shout", "Yell"}, set()),
    "crying": ("distress", {"Crying_and_sobbing"}, set()),
    "glass_breaking": ("distress", {"Shatter"}, set()),
    "laughter": ("confuser", {"Laughter", "Giggle", "Chuckle_and_chortle"}, set()),
    "cheering": ("confuser", {"Cheering"}, set()),
    "singing": ("confuser", {"Singing"}, set()),
    "dogs": ("confuser", {"Dog"}, set()),
    "speech": ("confuser", {"Speech", "Conversation"}, set()),
    "children_playing": ("confuser", set(), {"children", "kids", "playground"}),
    "tv": ("confuser", set(), {"tv", "television"}),
    # Added after the first results: the clips the confuser rule throws out.
    "cheering_with_shouts": ("mixed", {"Cheering"}, set()),
    "children_with_shouts": ("mixed", set(), {"children", "kids", "playground"}),
}
# A clip with any of these labels is never used as a confuser.
DISTRESS_LABELS = set().union(*(g[1] for g in GROUPS.values() if g[0] == "distress"))


def get(url):
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return response.read()
        except OSError:
            if attempt == 5:
                raise
            time.sleep(2 ** attempt * 3)


def cached(path, url):
    if not path.exists():
        part = path.with_suffix(path.suffix + ".part")
        part.write_bytes(get(url))
        part.rename(path)
    return path


def allowed(licence):
    """CC0 and CC BY only: no NonCommercial, no Sampling+."""
    return "/publicdomain/zero/" in licence or "/licenses/by/" in licence


def main(data_dir, manifest):
    data = Path(data_dir)
    (data / "audio").mkdir(parents=True, exist_ok=True)

    model = cached(data / "yamnet.tflite", MODEL_URL)
    if hashlib.sha256(model.read_bytes()).hexdigest() != MODEL_SHA256:
        sys.exit("model checksum differs from the one measured")

    clips = []
    for split in ("eval", "dev"):
        labels = cached(data / f"{split}.csv", f"{BASE}/labels/{split}.csv")
        info = cached(data / f"{split}_info.json",
                      f"{BASE}/metadata/{split}_clips_info_FSD50K.json")
        info = json.loads(info.read_text(encoding="utf-8"))
        with labels.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                meta = info[row["fname"]]
                if re.fullmatch(r"\d+", row["fname"]) and allowed(meta["license"]):
                    clips.append({
                        "clip_id": row["fname"], "split": split,
                        "labels": set(row["labels"].split(",")),
                        "tags": {t.lower() for t in meta["tags"]},
                        "uploader": meta["uploader"], "licence": meta["license"],
                    })

    chosen = {}
    for name, (kind, wanted, tags) in GROUPS.items():
        pool = [c for c in clips if (c["labels"] & wanted) or (c["tags"] & tags)]
        if kind == "confuser":
            pool = [c for c in pool if not c["labels"] & DISTRESS_LABELS]
        elif kind == "mixed":
            pool = [c for c in pool if c["labels"] & DISTRESS_LABELS]
        pool.sort(key=lambda c: int(c["clip_id"]))
        random.Random(f"{SEED}-{name}").shuffle(pool)
        per_uploader = {}
        taken = 0
        for clip in pool:
            if taken == MAX_PER_GROUP:
                break
            if per_uploader.get(clip["uploader"], 0) < MAX_PER_UPLOADER:
                per_uploader[clip["uploader"]] = per_uploader.get(clip["uploader"], 0) + 1
                chosen.setdefault(clip["clip_id"], (clip, []))[1].append(name)
                taken += 1
        print(f"{name}: {taken} of {len(pool)} eligible", flush=True)

    def download(item):
        clip_id, (clip, groups) = item
        url = f"{BASE}/clips/{clip['split']}/{clip_id}.wav"
        path = cached(data / "audio" / f"{clip_id}.wav", url)
        return {
            "clip_id": clip_id, "groups": ";".join(groups),
            "uploader": clip["uploader"], "licence": clip["licence"],
            "baby_tag": int(bool(clip["tags"] & {"baby", "infant", "newborn"})),
            "freesound_url": f"https://freesound.org/s/{clip_id}/",
            "download_url": url,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }

    items = sorted(chosen.items(), key=lambda item: int(item[0]))
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = []
        for row in pool.map(download, items):
            rows.append(row)
            if len(rows) % 100 == 0:
                print(f"downloaded {len(rows)}/{len(items)}", flush=True)
    with open(manifest, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} clips in {manifest}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
