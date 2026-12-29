"""Print the result tables (Markdown) from manifest.csv and scores.csv.

Usage: python -I report.py MANIFEST_CSV SCORES_CSV
Standard library only.
"""
import csv
import math
import random
import statistics
import sys

THRESHOLDS = (0.1, 0.3, 0.5)  # fixed before any clip was scored
RESAMPLES = 5000
DISTRESS = ("screaming", "shouting", "crying", "glass_breaking")
CONFUSERS = ("laughter", "cheering", "singing", "dogs", "speech", "children_playing", "tv")


def wilson(k, n, z=1.96):
    p = k / n
    centre = p + z * z / (2 * n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    scale = 1 + z * z / n
    return max(0.0, (centre - half) / scale), min(1.0, (centre + half) / scale)


def by_uploader(clips, threshold):
    """95% interval from resampling whole uploaders (their clips are not independent)."""
    totals = {}
    for clip in clips:
        hit = totals.setdefault(clip["uploader"], [0, 0])
        hit[0] += clip["score"] >= threshold
        hit[1] += 1
    groups = list(totals.values())
    rng = random.Random(2026)
    rates = []
    for _ in range(RESAMPLES):
        sample = rng.choices(groups, k=len(groups))
        rates.append(sum(g[0] for g in sample) / sum(g[1] for g in sample))
    rates.sort()
    return rates[int(0.025 * RESAMPLES)], rates[int(0.975 * RESAMPLES) - 1]


def cell(clips, threshold):
    k = sum(c["score"] >= threshold for c in clips)
    low, high = wilson(k, len(clips))
    c_low, c_high = by_uploader(clips, threshold)
    return (f"{k}/{len(clips)} = {100 * k / len(clips):.0f}% "
            f"({100 * low:.0f}-{100 * high:.0f}; {100 * c_low:.0f}-{100 * c_high:.0f})")


def table(title, rows):
    print(f"\n### {title}\n")
    print("| Group | Uploaders | Median s | "
          + " | ".join(f"score >= {t}" for t in THRESHOLDS) + " |")
    print("|---" * (3 + len(THRESHOLDS)) + "|")
    for name, clips in rows:
        print(f"| {name} | {len({c['uploader'] for c in clips})} | "
              f"{statistics.median(c['seconds'] for c in clips):.1f} | "
              + " | ".join(cell(clips, t) for t in THRESHOLDS) + " |")


def main(manifest, scores):
    with open(scores, encoding="utf-8") as handle:
        by_id = {row["clip_id"]: row for row in csv.DictReader(handle)}
    with open(manifest, encoding="utf-8") as handle:
        clips = list(csv.DictReader(handle))
    for clip in clips:
        clip["groups"] = clip["groups"].split(";")
        clip["score"] = float(by_id[clip["clip_id"]]["score"])
        clip["seconds"] = float(by_id[clip["clip_id"]]["seconds"])

    def members(*names):  # each clip once, even if it is in two groups
        return [c for c in clips if set(c["groups"]) & set(names)]

    table("Detection rate (distress clips flagged)",
          [(n, members(n)) for n in DISTRESS] + [("all distress", members(*DISTRESS))])
    table("False-alarm rate (other clips flagged)",
          [(n, members(n)) for n in CONFUSERS] + [("all confusers", members(*CONFUSERS))])
    crying = members("crying")
    table("Added after the first results: crying, split by the uploader's baby tags",
          [("crying, tagged baby", [c for c in crying if c["baby_tag"] == "1"]),
           ("crying, not tagged baby", [c for c in crying if c["baby_tag"] == "0"])])
    table("Added after the first results: cheering and children that also contain shouting, "
          "screaming, crying or glass labels (share flagged)",
          [(n, members(n)) for n in ("cheering_with_shouts", "children_with_shouts")])


if __name__ == "__main__":
    main(*sys.argv[1:3])
