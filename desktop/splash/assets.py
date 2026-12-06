"""Bundled resource locator for the INIT SEQUENCE.

Searches, in order:

1. ``TEKA_EYE_ASSETS_DIR`` environment override
2. the repository ``assets/`` directory (dev runs)
3. the PyInstaller ``sys._MEIPASS/assets`` bundle (frozen builds)

Returns ``None`` when nothing is found so widgets can fall back to a
vector-drawn brand eye instead of failing.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

LOGO_CANDIDATES = ("teka_eye_logo.png", "teka_eye_logo.jpg")
SOUND_AMBIENT = "splash_tone.wav"
SOUND_CONFIRM = "splash_confirm.wav"
SOUND_BLIP = "splash_blip.wav"


def assets_dir() -> Path | None:
    """Return the first existing assets directory, or None."""
    candidates: list[Path] = []
    env_dir = os.environ.get("TEKA_EYE_ASSETS_DIR", "")
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.append(Path(__file__).resolve().parents[2] / "assets")
    meipass = getattr(sys, "_MEIPASS", None)  # PyInstaller one-dir bundle
    if meipass:
        candidates.append(Path(meipass) / "assets")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def find_asset(filename: str) -> Path | None:
    """Return the path of a bundled asset file, or None."""
    base = assets_dir()
    if base is None:
        return None
    path = base / filename
    return path if path.is_file() else None


def logo_path() -> Path | None:
    """Return the TEKA EYE logo path (PNG preferred), when bundled."""
    for name in LOGO_CANDIDATES:
        path = find_asset(name)
        if path is not None:
            return path
    return None


def sound_path(name: str) -> Path | None:
    """Return a splash sound asset path when bundled."""
    return find_asset(name)
