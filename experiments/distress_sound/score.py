"""Run YAMNet over every clip in manifest.csv and write scores.csv.

Usage: python -I score.py DATA_DIR MANIFEST_CSV SCORES_CSV
"""
import csv
import hashlib
import sys
import zipfile
from pathlib import Path

import numpy as np
import soundfile
import soxr
from ai_edge_litert.interpreter import Interpreter

RATE = 16000
WINDOW = 15600  # 0.975 s, the model's input size
HOP = 7800
# Fixed before any clip was scored. "Children shouting" is deliberately left out.
DISTRESS = [
    "Shout", "Bellow", "Yell", "Screaming", "Crying, sobbing",
    "Baby cry, infant cry", "Whimper", "Wail, moan", "Shatter", "Breaking",
]


def windows(audio):
    """Overlapping windows; the tail and short clips are padded with silence."""
    count = 1 + max(0, -(-(len(audio) - WINDOW) // HOP))
    padded = np.zeros((count - 1) * HOP + WINDOW, dtype=np.float32)
    padded[: len(audio)] = audio
    return [padded[i * HOP: i * HOP + WINDOW] for i in range(count)]


def main(data_dir, manifest, out):
    data = Path(data_dir)
    model = data / "yamnet.tflite"
    with zipfile.ZipFile(model) as archive:  # the labels are inside the model file
        names = archive.read("yamnet_label_list.txt").decode().splitlines()
    wanted = [names.index(name) for name in DISTRESS]

    interpreter = Interpreter(model_path=str(model), num_threads=2)
    interpreter.allocate_tensors()
    in_detail = interpreter.get_input_details()[0]
    out_index = interpreter.get_output_details()[0]["index"]

    with open(manifest, encoding="utf-8") as handle:
        clips = list(csv.DictReader(handle))
    with open(out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["clip_id", "seconds", "score", "top_class"])
        for number, clip in enumerate(clips, 1):
            path = data / "audio" / f"{int(clip['clip_id'])}.wav"
            if hashlib.sha256(path.read_bytes()).hexdigest() != clip["sha256"]:
                sys.exit(f"{path.name} differs from the manifest")
            audio, rate = soundfile.read(path, dtype="float32", always_2d=True)
            audio = audio.mean(axis=1)
            if rate != RATE:
                audio = soxr.resample(audio, rate, RATE)
            best, label = 0.0, ""
            for window in windows(audio):
                interpreter.set_tensor(in_detail["index"], window.reshape(in_detail["shape"]))
                interpreter.invoke()
                scores = interpreter.get_tensor(out_index).reshape(-1, len(names))[0]
                top = max(wanted, key=lambda i: scores[i])
                if scores[top] >= best:
                    best, label = float(scores[top]), names[top]
            writer.writerow([clip["clip_id"], f"{len(audio) / RATE:.2f}", f"{best:.4f}", label])
            if number % 200 == 0:
                print(f"scored {number}/{len(clips)}", flush=True)
    print(f"{len(clips)} clips scored")


if __name__ == "__main__":
    main(*sys.argv[1:4])
