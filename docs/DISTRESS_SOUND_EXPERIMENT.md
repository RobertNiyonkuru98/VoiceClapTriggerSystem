# Distress-sound experiment (Stage E)

**Question:** can a free, pretrained sound model tell distress sounds from everyday sounds well enough
to be worth a next step?

**Answer:** it picks up much of crying and breaking glass, half or less of screaming, and very little
shouting, in clean short clips. It is **not evidence that it works in a home**, and it is not part of
the product.

## Headline numbers (clean clips, score threshold 0.3)

* Distress clips flagged: **279 of 550, 51%** (95% interval 45-56%, clustered by uploader).
* Other clips flagged (false alarms): **30 of 854, 4%** (95% interval 2-5%).
* At 0.1 the same figures are 70% and 15%; at 0.5 they are 40% and 1%.
* Children playing **with** shouting or screaming in the clip: 7 of 36 flagged, 19% (3-38%).

The pooled figures depend on the mix of sounds chosen here, so read the rows too.

## Results

Each cell is `flagged/clips = rate (Wilson 95% interval; 95% interval resampling whole uploaders)`.
The second interval is the more cautious one where one person recorded several clips. Where nothing
was flagged it collapses to 0-0, so use the first one there.

### Detection rate (distress clips flagged)

| Group | Uploaders | Median s | score >= 0.1 | score >= 0.3 | score >= 0.5 |
|---|---|---|---|---|---|
| screaming | 99 | 2.6 | 123/150 = 82% (75-87; 75-88) | 75/150 = 50% (42-58; 42-58) | 48/150 = 32% (25-40; 24-40) |
| shouting | 92 | 5.1 | 45/150 = 30% (23-38; 21-39) | 21/150 = 14% (9-20; 7-22) | 12/150 = 8% (5-13; 4-13) |
| crying | 68 | 9.7 | 99/111 = 89% (82-94; 83-95) | 83/111 = 75% (66-82; 64-84) | 74/111 = 67% (57-75; 56-77) |
| glass_breaking | 81 | 2.9 | 127/150 = 85% (78-90; 77-91) | 106/150 = 71% (63-77; 61-79) | 92/150 = 61% (53-69; 51-71) |
| all distress | 296 | 4.1 | 385/550 = 70% (66-74; 65-75) | 279/550 = 51% (47-55; 45-56) | 222/550 = 40% (36-45; 35-46) |

### False-alarm rate (other clips flagged)

| Group | Uploaders | Median s | score >= 0.1 | score >= 0.3 | score >= 0.5 |
|---|---|---|---|---|---|
| laughter | 107 | 4.2 | 24/150 = 16% (11-23; 10-23) | 3/150 = 2% (1-6; 0-4) | 0/150 = 0% (0-2; 0-0) |
| cheering | 81 | 10.0 | 36/150 = 24% (18-31; 16-33) | 8/150 = 5% (3-10; 1-10) | 4/150 = 3% (1-7; 1-6) |
| singing | 92 | 10.6 | 25/150 = 17% (12-23; 11-23) | 6/150 = 4% (2-8; 1-7) | 2/150 = 1% (0-5; 0-3) |
| dogs | 110 | 8.7 | 12/150 = 8% (5-13; 4-12) | 1/150 = 1% (0-4; 0-2) | 0/150 = 0% (0-2; 0-0) |
| speech | 105 | 4.0 | 15/150 = 10% (6-16; 5-16) | 7/150 = 5% (2-9; 1-8) | 3/150 = 2% (1-6; 0-5) |
| children_playing | 63 | 7.6 | 14/101 = 14% (8-22; 7-22) | 5/101 = 5% (2-11; 1-10) | 0/101 = 0% (0-4; 0-0) |
| tv | 13 | 3.3 | 1/14 = 7% (1-31; 0-23) | 0/14 = 0% (0-22; 0-0) | 0/14 = 0% (0-22; 0-0) |
| all confusers | 466 | 7.5 | 125/854 = 15% (12-17; 12-17) | 30/854 = 4% (2-5; 2-5) | 9/854 = 1% (1-2; 0-2) |

### Added after the first results: crying, split by the uploader's baby tags

| Group | Uploaders | Median s | score >= 0.1 | score >= 0.3 | score >= 0.5 |
|---|---|---|---|---|---|
| crying, tagged baby | 31 | 10.3 | 58/61 = 95% (87-98; 88-100) | 54/61 = 89% (78-94; 75-97) | 51/61 = 84% (72-91; 70-94) |
| crying, not tagged baby | 38 | 9.4 | 41/50 = 82% (69-90; 71-92) | 29/50 = 58% (44-71; 44-72) | 23/50 = 46% (33-60; 33-60) |

### Added after the first results: cheering and children that also contain shouting, screaming, crying or glass labels (share flagged)

| Group | Uploaders | Median s | score >= 0.1 | score >= 0.3 | score >= 0.5 |
|---|---|---|---|---|---|
| cheering_with_shouts | 43 | 8.9 | 9/63 = 14% (8-25; 5-25) | 1/63 = 2% (0-8; 0-5) | 0/63 = 0% (0-6; 0-0) |
| children_with_shouts | 23 | 4.7 | 18/36 = 50% (34-66; 30-70) | 7/36 = 19% (10-35; 3-38) | 5/36 = 14% (6-29; 3-24) |

## How it was measured

* **Model:** YAMNet (521 AudioSet classes, Apache 2.0), the TFLite file Google serves for MediaPipe:
  <https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite>
  (SHA-256 `4d8b4a53...c584faf`, checked by `fetch.py`), run on a CPU with `ai-edge-litert`.
  Nothing was trained or tuned.
* **Audio:** FSD50K (Fonseca et al., DOI [10.5281/zenodo.4060432](https://doi.org/10.5281/zenodo.4060432),
  collection licence CC BY 4.0), recordings from Freesound, fetched one by one from
  <https://huggingface.co/datasets/Fhrozen/FSD50k> at revision `ccf1acaf`. This is a third-party
  mirror; its files were not compared with the Zenodo archives.
* **Licences:** only CC0 (644 clips) and CC BY 3.0 (810), including the 50 clips used only in the
  last table. NonCommercial and Sampling+ clips
  were left out. Every clip's licence, uploader, Freesound page, download URL and SHA-256 is in
  [`manifest.csv`](../experiments/distress_sound/manifest.csv), which also serves as the attribution
  list. No audio is committed.
* **Selection:** FSD50K's `eval` and `dev` parts, chosen with a fixed seed, at most 150 clips per
  group and 5 per uploader per group. A clip in two groups counts once in the pooled rows.
* **Groups:** distress groups come from the dataset's labels (Screaming; Shout or Yell; Crying and
  sobbing; Shatter). Laughter, cheering, singing, dogs and speech also come from labels. Children
  playing and TV come from **uploaders' tags**, which are not verified descriptions of the sound.
  Confuser clips that also carry a distress label were removed.
* **Score:** the clip is cut into 0.975 s windows every 0.49 s. Its score is the highest score in any
  window of: Shout, Bellow, Yell, Screaming, Crying/sobbing, Baby cry, Whimper, Wail/moan, Shatter,
  Breaking. A clip is flagged when the score reaches the threshold.
* **Fixed beforehand:** the class list and the three thresholds were set before any clip was scored.
* **Added afterwards:** the last two tables (baby tags, and the removed confusers), because the first
  results raised those questions. Adding them did not change any earlier score.

## What the numbers mean

* **Shouting is mostly missed** (14% at 0.3). A shout for help is exactly what a home system would
  want to hear, so this model alone does not cover it.
* **Crying looks better than it is for adults.** 61 of the 111 crying clips are tagged as babies.
  Those are flagged 89% of the time at 0.3, the others 58%.
* **Lowering the threshold buys detection with false alarms:** at 0.1 roughly one in six laughter and
  singing clips and one in four cheering clips are flagged.
* **The false-alarm table is kinder than real life.** The label rule removed 67 cheering and 39
  children clips that had shouting, screaming or similar in them. The extra table shows the children
  ones are flagged far more often than the rest.

## Limits

* **Clean clips, not real homes.** Freesound clips are mostly deliberate, close recordings. There was
  no room echo, distance, wall, radio underneath, cheap microphone or Raspberry Pi in this test.
* **Acted or unknown.** We do not know which screams and cries are real distress. Most public
  "screams" are performed, play or excitement.
* **Not Rwanda.** Languages, homes, street noise and TV were not chosen to match.
* **Intimate sounds cannot be tested.** No suitable, consented, freely licensed set was used, and one
  should not be collected casually. How often the model would flag them is unknown. This stays an
  open limit for any always-listening feature.
* **TV is not tested in practice:** 14 tagged clips, too few and not verified.
* **No false alarms per day or per home.** These are rates per chosen clip. Longer clips get more
  windows and so more chances to be flagged.
* **Labels are imperfect.** No clip was listened to for this report. The `dev` part (two thirds of
  the clips) is less thoroughly labelled than `eval`, so some confusers may hold unlabelled shouts.
* **AudioSet-trained model, Freesound test clips.** These are separate sources, but we did not check
  for duplicates.

## What this allows

* No product change. Nothing here listens, alerts or dispatches.
* If it is ever used, a detection may only **ask "Are you OK?"**. It must never dispatch on a guess.
* Before that: recordings made with consent in real homes, on the real microphone, including long
  stretches of ordinary life to measure false prompts per day; a decision on privacy and consent for
  everyone in the home; and a separate answer for shouted words (for example the existing keyword
  listening).

**For investors:** "We ran a small test of a free model on 1,404 public clips. It flagged about half
of the distress clips and 4% of the other clips at a middle setting, and it missed most shouting. It
is an early experiment, not a feature."

## Reproduce

Python 3.12, about 1.1 GB of downloads. From the repository root:

```bash
python -m venv /tmp/distress-venv
/tmp/distress-venv/bin/pip install -r experiments/distress_sound/requirements.txt
cd experiments/distress_sound
/tmp/distress-venv/bin/python -I fetch.py ~/distress-data manifest.csv
/tmp/distress-venv/bin/python -I score.py ~/distress-data manifest.csv scores.csv
/tmp/distress-venv/bin/python -I report.py manifest.csv scores.csv
```

`report.py` needs no downloads: it rebuilds the tables from the committed `manifest.csv` and
`scores.csv`.
