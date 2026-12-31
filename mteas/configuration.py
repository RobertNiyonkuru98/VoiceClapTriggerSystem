"""Configuration module for MTEAS.

Maps to the SRS `Configuration` class. Holds all tunable settings (keyword,
clap pattern, countdown, categories) and supports saving/loading a profile
store as JSON so settings are NOT hardcoded (FR1.2, FR4.2, NFR3.1).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional


# Default emergency categories and the spoken words that map to them (FR3.2).
DEFAULT_CATEGORIES: Dict[str, List[str]] = {
    "fire": ["fire", "burning", "smoke", "flame"],
    "health": ["health", "medical", "ambulance", "sick", "hurt", "injured", "help", "emergency"],
    "danger": ["danger", "police", "attack", "violence", "safe", "threat"],
}

# Naming a service must always reach it, also with category lists saved earlier.
SERVICE_WORDS = {"police": "danger", "ambulance": "health"}

# Service when no word is recognised, by clap count (same as the firmware). Without
# it the alert is "general", which no responder console lists.
DEFAULT_CLAP_CATEGORIES = {"2": "health", "3": "fire", "4": "danger"}


@dataclass
class Configuration:
    """A single named profile of settings."""
    keyword: str = "help"
    threshold: int = 700                 # mic energy threshold for a clap onset
    clap_pattern: int = 2                # required claps to confirm intent (FR2.3)
    clap_window_seconds: float = 5.0     # time allowed to clap after keyword (FR2.2)
    modifier_window_seconds: float = 4.5  # time allowed for modifier word (FR3.3)
    countdown_seconds: int = 10          # cancellation window length (FR4.1/FR4.2)
    watch_entry_seconds: int = 30        # door opened: time to turn the watch off
    watch_exit_seconds: int = 45         # "Away": time to go out and close the door
    mic_sample_rate: int = 44100
    mic_block_size: int = 1024
    mic_device_index: Optional[int] = None  # PyAudio input device; None = system default
    keyword_engine: str = "vosk"         # "vosk" (offline) or "google" (audio leaves the machine)
    # Google is used only if this is True too. Profiles saved before offline speech
    # hold "google" merely because it was the default; they have no opt-in.
    online_speech_opt_in: bool = False
    dispatch_channel: str = "backend"    # "simulated", "email", or "backend"
    responder_email: str = ""            # recipient of email dispatch
    backend_url: str = "https://mteas-backend.onrender.com"  # MTEAS backend API base URL (FR7.1)
    device_token: str = ""               # Unique token linking this device to a registered household (FR7.1)
    quiet_alerts: bool = False           # alerts are screen only: no speech, no listening
    # A responder who accepted an alert may listen. Off unless the household turns
    # it on on this device; nothing from a server ever changes it.
    live_listening: bool = False
    # Saying the keyword three times in a short time starts the countdown without
    # claps (for tied or injured hands). Off unless the household turns it on.
    help_three_times: bool = False
    voice_language: str = ""             # recordings in voices/<name>/; "" = computer speech
    auto_calibrate_on_start: bool = True  # recalibrate threshold from ambient noise every "Start Listening"
    categories: Dict[str, List[str]] = field(
        default_factory=lambda: dict(DEFAULT_CATEGORIES)
    )
    # Fallback category by exact clap count, used when no modifier word is
    # recognised (or none is spoken) so an emergency is never silently left
    # as "general" just because speech recognition missed the modifier.
    # Keys are the clap count as a string (JSON requires string keys).
    clap_category_map: Dict[str, str] = field(
        default_factory=lambda: dict(DEFAULT_CLAP_CATEGORIES)
    )

    @property
    def speech_engine(self) -> str:
        """The engine that is actually used."""
        return "google" if self.keyword_engine == "google" and self.online_speech_opt_in is True else "vosk"

    def choose_engine(self, engine: str) -> None:
        """A person picked an engine; picking "google" is the opt-in."""
        self.keyword_engine = engine
        self.online_speech_opt_in = engine == "google"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Configuration":
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        cfg = cls(**known)
        cfg.keyword_engine = cfg.speech_engine
        cfg.live_listening = cfg.live_listening is True
        cfg.help_three_times = cfg.help_three_times is True
        used = {w for words in cfg.categories.values() for w in words}
        for word, category in SERVICE_WORDS.items():
            if word not in used:
                cfg.categories[category] = cfg.categories.get(category, []) + [word]
        return cfg


class ConfigStore:
    """Manages multiple named profiles + the active one (FR1.2 configurable)."""

    def __init__(self, profiles: Optional[Dict[str, Configuration]] = None,
                 active: str = "default"):
        if profiles is None:
            profiles = {"default": Configuration()}
        self.profiles = profiles
        self.active = active if active in profiles else next(iter(profiles))

    @property
    def current(self) -> Configuration:
        return self.profiles[self.active]

    def set_active(self, name: str) -> None:
        if name not in self.profiles:
            raise KeyError(f"Unknown profile: {name}")
        self.active = name

    def add_profile(self, name: str, config: Optional[Configuration] = None) -> None:
        self.profiles[name] = config or Configuration()

    def to_dict(self) -> dict:
        return {
            "active": self.active,
            "profiles": {n: c.to_dict() for n, c in self.profiles.items()},
        }

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load(cls, path: str) -> "ConfigStore":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        profiles = {
            n: Configuration.from_dict(c)
            for n, c in data.get("profiles", {}).items()
        }
        if not profiles:
            profiles = {"default": Configuration()}
        return cls(profiles=profiles, active=data.get("active", "default"))

    @classmethod
    def default(cls) -> "ConfigStore":
        return cls(profiles={"default": Configuration()}, active="default")
