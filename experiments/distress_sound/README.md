# Distress-sound experiment (Stage E): plan, not yet run

No results yet. No product integration; any future use only asks "Are you OK?" and never dispatches.

## Candidate sources (checked on the hosting APIs, nothing downloaded yet)

* Audio: FSD50K, DOI 10.5281/zenodo.4060432, per-clip mirror
  https://huggingface.co/datasets/Fhrozen/FSD50k (revision ccf1acaff12f3f4a4c10052dddafbb6d22152c9b).
  Keep only CC0 and CC BY clips, using the per-clip licence in the metadata. Commit no audio.
* Model: YAMNet TFLite (Apache 2.0),
  https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite
  (URL not yet tested), run with `ai-edge-litert`.

## Choices to fix before seeing any score

* Clip score: highest score of any distress class (screaming, shout, yell, crying, baby cry, whimper,
  wail, shatter/breaking) over all windows. "Children shouting" is not a distress class.
* Thresholds: 0.1, 0.3, 0.5.
* Report counts, Wilson 95% intervals and intervals clustered by uploader.
* Confusers: laughter, cheering, singing, dogs; TV and children playing by uploader tags (check the
  counts first; these are not verified labels).

## Limits

Clean clips, not real homes. Intimate sounds cannot be tested.
