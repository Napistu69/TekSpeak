"""TekSpeak settings, saved as JSON in the per-user settings folder."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from . import paths

SPEED_MIN, SPEED_MAX = 0.5, 2.0
ENGINES = ("neural", "windows", "test")


def clamp_speed(v: float) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 1.0
    return round(min(SPEED_MAX, max(SPEED_MIN, v)), 2)


def clamp_volume(v: int) -> int:
    try:
        v = int(round(float(v)))
    except (TypeError, ValueError):
        return 100
    return min(100, max(0, v))


@dataclass
class Settings:
    engine: str = "neural"            # "neural" (offline Kokoro), "windows" (SAPI5), "test" (silent test voice)
    neural_voice: str = "af_heart"
    windows_voice: str = ""           # SAPI voice id; "" = Windows default
    speed: float = 1.0                # 0.5 .. 2.0
    volume: int = 100                 # 0 .. 100
    clip_enabled: bool = False        # "Read what I copy"
    clip_autoplay: bool = True        # start reading the copied text straight away
    clip_ignore_duplicates: bool = True
    clip_min_chars: int = 3
    check_updates_on_start: bool = False
    last_folder: str = ""

    def normalized(self) -> "Settings":
        self.speed = clamp_speed(self.speed)
        self.volume = clamp_volume(self.volume)
        if self.engine not in ENGINES:
            self.engine = "neural"
        try:
            self.clip_min_chars = min(500, max(1, int(self.clip_min_chars)))
        except (TypeError, ValueError):
            self.clip_min_chars = 3
        for name in ("clip_enabled", "clip_autoplay", "clip_ignore_duplicates", "check_updates_on_start"):
            setattr(self, name, bool(getattr(self, name)))
        for name in ("neural_voice", "windows_voice", "last_folder"):
            if not isinstance(getattr(self, name), str):
                setattr(self, name, "")
        return self

    @classmethod
    def path(cls) -> Path:
        return paths.config_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        try:
            data = json.loads(cls.path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return s
        if isinstance(data, dict):
            names = {f.name for f in fields(cls)}
            for k, v in data.items():
                if k in names:
                    setattr(s, k, v)
        return s.normalized()

    def save(self) -> None:
        self.normalized()
        target = self.path()
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".settings-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(asdict(self), fh, indent=2)
        os.replace(tmp, target)
