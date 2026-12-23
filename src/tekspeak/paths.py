"""Per-user locations, cross-platform, without depending on Qt."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .branding import APP_NAME


def config_dir() -> Path:
    """Settings folder. TEKSPEAK_CONFIG_DIR overrides it (tests, portable checks)."""
    override = os.environ.get("TEKSPEAK_CONFIG_DIR")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / APP_NAME
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP_NAME.lower()
    base.mkdir(parents=True, exist_ok=True)
    return base


def data_dir() -> Path:
    """Local app data folder for downloaded voice packs (Windows: %LOCALAPPDATA%\\TekSpeak)."""
    override = os.environ.get("TEKSPEAK_DATA_DIR")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / APP_NAME
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / APP_NAME.lower()
    base.mkdir(parents=True, exist_ok=True)
    return base


def voices_dir() -> Path:
    d = data_dir() / "voices"
    d.mkdir(parents=True, exist_ok=True)
    return d


def app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


def app_icon_path() -> Path | None:
    base = app_base_dir()
    for cand in (base / "icon" / "icon.ico", base / "packaging" / "icon.ico", base / "icon.ico",
                 base / "packaging" / "icon" / "tekspeak-icon-256.png"):
        if cand.is_file():
            return cand
    return None
