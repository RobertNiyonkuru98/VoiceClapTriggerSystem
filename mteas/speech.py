"""Speech recognition: offline (Vosk) by default, Google only if explicitly chosen.

One `SpeechRecogniser` serves every listening window (keyword, category, the
answers after an alert). Only the answer windows use a constrained grammar: it
helped short answers in noise, but made other words sound like the keyword or a
category. There is NO fallback: if Vosk or its model is missing,
`problem()` says so, voice triggers stay off and no audio goes anywhere.

Model: `python scripts/get_speech_model.py` puts it in `models/` (git-ignored).
MTEAS_VOSK_MODEL can point at another model folder.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
from pathlib import Path
from typing import Iterable, List, Optional

log = logging.getLogger("mteas.speech")

MODEL_NAME = "vosk-model-small-en-us-0.15"
UNKNOWN = "[unk]"            # lets the recogniser say "none of these words"
_FETCH = "run: python scripts/get_speech_model.py"

_models: dict = {}
_models_lock = threading.Lock()


def model_path() -> Path:
    override = os.environ.get("MTEAS_VOSK_MODEL")
    if override:
        return Path(override)
    if getattr(sys, "frozen", False):                 # PyInstaller build
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "models" / MODEL_NAME


def load_model(path: Path):
    """Load (once) the Vosk model in `path`. Raises RuntimeError with a plain reason."""
    key = str(path)
    with _models_lock:
        if key in _models:
            return _models[key]
        try:
            import vosk
        except Exception as exc:
            raise RuntimeError(f"the vosk package is not installed ({type(exc).__name__}) - "
                               "run: python -m pip install vosk")
        # checked here: vosk must never be left to look for (or download) a model itself
        if not (path / "am" / "final.mdl").is_file():
            raise RuntimeError(f"the speech model is missing from {path} - {_FETCH}")
        vosk.SetLogLevel(-1)
        try:
            model = vosk.Model(str(path))
        except Exception:
            raise RuntimeError(f"the speech model in {path} could not be loaded - {_FETCH}")
        _models[key] = model
        return model


def unknown_words(model, phrases: Iterable[str]) -> List[str]:
    """Words the model has never heard of: it can not recognise them."""
    words = {w for p in phrases for w in p.lower().split()}
    return sorted(w for w in words if model.vosk_model_find_word(w) < 0)


def _vosk_text(model, frames: List[bytes], sample_rate: int,
               words: Optional[Iterable[str]]) -> str:
    import vosk
    if words is None:
        rec = vosk.KaldiRecognizer(model, sample_rate)
    else:
        grammar = list(dict.fromkeys(
            p for p in (" ".join(w.lower().split()) for w in words)
            if p and not unknown_words(model, [p])))
        if not grammar:
            return ""
        rec = vosk.KaldiRecognizer(model, sample_rate, json.dumps(grammar + [UNKNOWN]))
    data = b"".join(frames)
    parts = []
    for i in range(0, len(data), 8000):
        if rec.AcceptWaveform(data[i:i + 8000]):      # a pause ended an utterance
            parts.append(json.loads(rec.Result()).get("text", ""))
    parts.append(json.loads(rec.FinalResult()).get("text", ""))
    return " ".join(w for p in parts for w in p.split() if w != UNKNOWN).lower()


def _google_text(frames: List[bytes], sample_rate: int) -> str:
    try:
        import speech_recognition as sr
        audio = sr.AudioData(b"".join(frames), sample_rate, 2)
        return sr.Recognizer().recognize_google(audio).lower()
    except Exception:
        return ""


class SpeechRecogniser:
    """Reads the engine and keyword from `config` on every call, so a settings
    change applies without restarting."""

    takes_words = True      # the Listener passes the words expected in each window

    def __init__(self, config):
        self.config = config
        self._warned: set = set()

    @property
    def engine(self) -> str:
        return self.config.speech_engine

    def problem(self) -> Optional[str]:
        """Why speech can not be recognised right now, or None if it can."""
        if self.engine == "google":
            try:
                import speech_recognition  # noqa: F401
            except Exception:
                return "the SpeechRecognition package is not installed"
            return None
        try:
            model = load_model(model_path())
        except RuntimeError as exc:
            return str(exc)
        missing = unknown_words(model, [self.config.keyword])
        if missing or not self.config.keyword.strip():
            return (f"the keyword '{self.config.keyword}' can never be heard: the speech model does not "
                    f"know the word {', '.join(missing) or '(empty)'} - choose an ordinary English word")
        return None

    def warnings(self) -> List[str]:
        """Category words the offline model can not recognise (not fatal)."""
        if self.engine != "vosk":
            return []
        try:
            model = load_model(model_path())
        except RuntimeError:
            return []
        missing = unknown_words(model, [w for ws in self.config.categories.values() for w in ws])
        return ([f"category word(s) not in the speech model, they will never be heard: "
                 f"{', '.join(missing)}"] if missing else [])

    def __call__(self, frames: List[bytes], sample_rate: int,
                 words: Optional[Iterable[str]] = None) -> str:
        if not frames:
            return ""
        if self.engine == "google":
            if "google" not in self._warned:
                self._warned.add("google")
                log.warning("ONLINE speech recognition is on: audio is sent to Google")
            return _google_text(frames, sample_rate)
        return _vosk_text(load_model(model_path()), frames, sample_rate, words)
