"""TEKA EYE INIT SEQUENCE configuration (pure Python, no Qt).

Loaded from ``~/.teka_eye/splash.json`` by default. Every value is
clamped to a safe range, unknown keys are ignored, and a corrupt or
missing file silently falls back to defaults. Environment variables
override the file for one-off launches:

* ``TEKA_EYE_SPLASH``          ``0`` disables the sequence entirely.
* ``TEKA_EYE_SPLASH_SECONDS``  overrides the cinematic duration.
* ``TEKA_EYE_SPLASH_CONFIG``   path to an alternative config file.

The mute preference is persisted here, so the ``M`` shortcut on the
splash screen is remembered across runs.

This module contains no OS-level behavior: enabling the sequence only
shows a Qt window on screen. It never touches wallpaper, lock screen,
boot settings, shells, or USB autorun.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Dict

ENV_PREFIX = "TEKA_EYE_"
DEFAULT_CONFIG_PATH = Path.home() / ".teka_eye" / "splash.json"

MIN_DURATION_S = 8.0
MAX_DURATION_S = 45.0
MIN_FPS = 10
MAX_FPS = 60


@dataclass
class SplashConfig:
    """User-tunable settings for the INIT SEQUENCE presentation."""

    enabled: bool = True
    duration_seconds: float = 20.0
    sound_enabled: bool = True
    sound_volume: float = 0.6
    step_blips: bool = True
    matrix_enabled: bool = True
    matrix_fps: int = 24
    matrix_density: float = 0.7
    gold_column_ratio: float = 0.04
    scan_enabled: bool = True
    glitch_enabled: bool = True
    target_fps: int = 30
    full_screen: bool = True
    skip_key: str = "esc"
    show_skip_hint: bool = True
    extra_boot_lines: list[str] = field(default_factory=list)

    def validate(self) -> "SplashConfig":
        """Coerce and clamp numeric fields into their safe ranges."""
        try:
            self.duration_seconds = float(
                min(MAX_DURATION_S, max(MIN_DURATION_S, float(self.duration_seconds)))
            )
            self.matrix_fps = int(min(MAX_FPS, max(MIN_FPS, int(self.matrix_fps))))
            self.target_fps = int(min(MAX_FPS, max(MIN_FPS, int(self.target_fps))))
            self.matrix_density = float(min(1.0, max(0.1, float(self.matrix_density))))
            self.gold_column_ratio = float(
                min(0.25, max(0.0, float(self.gold_column_ratio)))
            )
            self.sound_volume = float(min(1.0, max(0.0, float(self.sound_volume))))
        except (TypeError, ValueError):
            # any non-numeric corruption: reset every tunable to defaults
            pristine = SplashConfig()
            for key, value in asdict(pristine).items():
                setattr(self, key, value)
        self.skip_key = (self.skip_key or "esc").strip().lower() or "esc"
        return self


def config_path() -> Path:
    """Resolve the config file path (env override aware)."""
    raw = os.environ.get(ENV_PREFIX + "SPLASH_CONFIG", "")
    return Path(raw) if raw else DEFAULT_CONFIG_PATH


def _apply_env(cfg: SplashConfig) -> SplashConfig:
    """Apply TEKA_EYE_SPLASH* environment overrides on top of the file."""
    env = os.environ
    flag = env.get(ENV_PREFIX + "SPLASH")
    if flag is not None and flag.strip() != "":
        cfg.enabled = flag.strip().lower() not in {"0", "false", "no", "off"}
    raw_secs = env.get(ENV_PREFIX + "SPLASH_SECONDS")
    if raw_secs:
        try:
            cfg.duration_seconds = float(raw_secs)
        except ValueError:
            pass
    return cfg


def _type_matches(default: Any, value: Any) -> bool:
    """Check a loaded value against the field's default type."""
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(default, str):
        return isinstance(value, str)
    if isinstance(default, list):
        return isinstance(value, list)
    return True


def load_config(path: Path | None = None) -> SplashConfig:
    """Load the splash configuration with defaults-on-error semantics."""
    cfg = SplashConfig()
    target = path or config_path()
    try:
        raw: Dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            known = asdict(SplashConfig())
            for key, value in raw.items():
                if key in known and _type_matches(known[key], value):
                    setattr(cfg, key, value)
    except (OSError, ValueError):
        pass  # missing/corrupt file: defaults are fine
    _apply_env(cfg)
    return cfg.validate()


def save_config(cfg: SplashConfig, path: Path | None = None) -> bool:
    """Persist the config; returns True when the write succeeded."""
    target = path or config_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(asdict(cfg), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return True
    except OSError:
        return False


def with_mute(cfg: SplashConfig, muted: bool) -> SplashConfig:
    """Return a copy of ``cfg`` with ``sound_enabled`` set to not-muted."""
    return replace(cfg, sound_enabled=not muted)
