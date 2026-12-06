"""Unit tests for INIT SEQUENCE configuration (pure logic, no Qt)."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from desktop.splash.config import (
    MAX_DURATION_S,
    MIN_DURATION_S,
    SplashConfig,
    _apply_env,
    load_config,
    save_config,
    with_mute,
)


class ConfigDefaultsTests(unittest.TestCase):
    """Defaults and validation clamping."""

    def test_defaults(self) -> None:
        cfg = SplashConfig()
        self.assertTrue(cfg.enabled)
        self.assertEqual(cfg.duration_seconds, 20.0)
        self.assertTrue(cfg.sound_enabled)
        self.assertTrue(cfg.matrix_enabled)
        self.assertTrue(cfg.scan_enabled)
        self.assertEqual(cfg.skip_key, "esc")

    def test_validate_clamps_duration(self) -> None:
        cfg = SplashConfig(duration_seconds=500.0).validate()
        self.assertEqual(cfg.duration_seconds, MAX_DURATION_S)
        cfg = SplashConfig(duration_seconds=0.1).validate()
        self.assertEqual(cfg.duration_seconds, MIN_DURATION_S)

    def test_validate_clamps_fps_and_density(self) -> None:
        cfg = SplashConfig(matrix_fps=999, target_fps=0, matrix_density=7.0).validate()
        self.assertLessEqual(cfg.matrix_fps, 60)
        self.assertGreaterEqual(cfg.target_fps, 10)
        self.assertLessEqual(cfg.matrix_density, 1.0)

    def test_with_mute(self) -> None:
        cfg = SplashConfig(sound_enabled=True)
        muted = with_mute(cfg, muted=True)
        self.assertFalse(muted.sound_enabled)
        self.assertTrue(cfg.sound_enabled)  # original untouched


class ConfigFileTests(unittest.TestCase):
    """Load/save round-trips and corrupt-file resilience."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "splash.json"
        # isolate env overrides for every test
        for name in ("TEKA_EYE_SPLASH", "TEKA_EYE_SPLASH_SECONDS", "TEKA_EYE_SPLASH_CONFIG"):
            os.environ.pop(name, None)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_roundtrip(self) -> None:
        cfg = SplashConfig(duration_seconds=12.5, sound_enabled=False)
        self.assertTrue(save_config(cfg, self.path))
        loaded = load_config(self.path)
        self.assertEqual(loaded.duration_seconds, 12.5)
        self.assertFalse(loaded.sound_enabled)

    def test_missing_file_uses_defaults(self) -> None:
        loaded = load_config(self.path)  # does not exist
        self.assertEqual(loaded.duration_seconds, 20.0)
        self.assertTrue(loaded.enabled)

    def test_corrupt_file_uses_defaults(self) -> None:
        self.path.write_text("{not json!!", encoding="utf-8")
        loaded = load_config(self.path)
        self.assertTrue(loaded.enabled)

    def test_unknown_keys_ignored(self) -> None:
        self.path.write_text(json.dumps({"duration_seconds": 9.0, "hax": "x"}), encoding="utf-8")
        loaded = load_config(self.path)
        self.assertEqual(loaded.duration_seconds, 9.0)
        self.assertFalse(hasattr(loaded, "hax"))

    def test_wrong_types_keep_defaults(self) -> None:
        self.path.write_text(json.dumps({"duration_seconds": ["nope"]}), encoding="utf-8")
        loaded = load_config(self.path)
        self.assertEqual(loaded.duration_seconds, 20.0)


class ConfigEnvTests(unittest.TestCase):
    """TEKA_EYE_SPLASH* environment overrides."""

    def setUp(self) -> None:
        for name in ("TEKA_EYE_SPLASH", "TEKA_EYE_SPLASH_SECONDS"):
            os.environ.pop(name, None)

    def tearDown(self) -> None:
        for name in ("TEKA_EYE_SPLASH", "TEKA_EYE_SPLASH_SECONDS"):
            os.environ.pop(name, None)

    def test_disable_via_env(self) -> None:
        with mock.patch.dict(os.environ, {"TEKA_EYE_SPLASH": "0"}):
            cfg = _apply_env(SplashConfig())
            self.assertFalse(cfg.enabled)

    def test_enable_via_env(self) -> None:
        with mock.patch.dict(os.environ, {"TEKA_EYE_SPLASH": "true"}):
            cfg = _apply_env(SplashConfig(enabled=False))
            self.assertTrue(cfg.enabled)

    def test_duration_via_env(self) -> None:
        with mock.patch.dict(os.environ, {"TEKA_EYE_SPLASH_SECONDS": "31"}):
            cfg = _apply_env(SplashConfig()).validate()
            self.assertEqual(cfg.duration_seconds, 31.0)

    def test_bad_duration_env_ignored(self) -> None:
        with mock.patch.dict(os.environ, {"TEKA_EYE_SPLASH_SECONDS": "abc"}):
            cfg = _apply_env(SplashConfig())
            self.assertEqual(cfg.duration_seconds, 20.0)


if __name__ == "__main__":
    unittest.main()
