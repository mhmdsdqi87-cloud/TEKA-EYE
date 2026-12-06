"""Optional sound playback for the INIT SEQUENCE.

Uses ``QtMultimedia.QSoundEffect`` when available (it ships with the
standard Windows PySide6 install) and degrades to a silent no-op when
the module or the WAV assets are missing, so the splash never fails
because of audio.

Mute state is mirrored into ``SplashConfig.sound_enabled`` and saved to
disk so the preference survives restarts. All files played live in the
repository ``assets/`` folder; nothing is installed system-wide.
"""
from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import QObject, QPropertyAnimation

from desktop.splash import assets as splash_assets
from desktop.splash.config import SplashConfig, save_config

log = logging.getLogger(__name__)

try:  # QtMultimedia is optional in minimal installs
    from PySide6.QtMultimedia import QSoundEffect

    _QTMM_ERROR: Optional[Exception] = None
except Exception as exc:  # pragma: no cover - depends on the install
    QSoundEffect = None  # type: ignore[assignment]
    _QTMM_ERROR = exc


class SoundEngine(QObject):
    """Ambient loop + step blip + completion chime with mute support."""

    def __init__(self, config: SplashConfig, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._config = config
        self._muted = not config.sound_enabled
        self._ambient: Optional["QSoundEffect"] = None
        self._blip: Optional["QSoundEffect"] = None
        self._confirm: Optional["QSoundEffect"] = None
        self._fade: Optional[QPropertyAnimation] = None
        if QSoundEffect is None:
            log.info("splash sound disabled (QtMultimedia unavailable: %s)", _QTMM_ERROR)
            return
        self._ambient = self._make(splash_assets.SOUND_AMBIENT, loop_count=-1)
        self._blip = self._make(splash_assets.SOUND_BLIP, loop_count=1)
        self._confirm = self._make(splash_assets.SOUND_CONFIRM, loop_count=1)
        self._apply_volume()

    # -- setup ---------------------------------------------------------

    def _make(self, name: str, loop_count: int) -> Optional["QSoundEffect"]:
        """Load one WAV into a QSoundEffect, or None when unavailable."""
        path = splash_assets.sound_path(name)
        if path is None:
            return None
        try:
            effect = QSoundEffect(self)
            effect.setSource(path.toUri())
            effect.setLoopCount(loop_count)
            return effect
        except Exception:  # bad file or audio backend: stay silent
            log.warning("splash sound %s could not be loaded", name, exc_info=True)
            return None

    def _apply_volume(self) -> None:
        """Push the configured volume to all loaded effects."""
        base = 0.0 if self._muted else float(self._config.sound_volume)
        for effect, factor in (
            (self._ambient, 1.0),
            (self._blip, 0.28),
            (self._confirm, 0.9),
        ):
            if effect is not None:
                effect.setVolume(max(0.0, min(1.0, base * factor)))

    # -- public API ------------------------------------------------------

    @property
    def muted(self) -> bool:
        """True when playback is muted."""
        return self._muted

    def start_ambient(self) -> None:
        """Begin the looping ambient bed (if not muted)."""
        if self._ambient is None or self._muted:
            return
        try:
            self._ambient.play()
        except Exception:
            pass

    def stop_ambient(self, fade_ms: int = 600) -> None:
        """Fade the ambient bed out and stop it."""
        if self._ambient is None:
            return
        try:
            if fade_ms > 0 and not self._muted:
                self._fade = QPropertyAnimation(self._ambient, b"volume", self)
                self._fade.setDuration(fade_ms)
                self._fade.setStartValue(self._ambient.volume())
                self._fade.setEndValue(0.0)
                self._fade.finished.connect(self._ambient.stop)  # type: ignore[union-attr]
                self._fade.start()
            else:
                self._ambient.stop()
        except Exception:
            pass

    def play_step_blip(self) -> None:
        """Play the soft per-step terminal tick."""
        if self._blip is None or self._muted:
            return
        try:
            self._blip.play()
        except Exception:
            pass

    def play_confirm(self) -> None:
        """Play the completion chime."""
        if self._confirm is None or self._muted:
            return
        try:
            self._confirm.play()
        except Exception:
            pass

    def set_muted(self, muted: bool, persist: bool = True) -> bool:
        """Mute/unmute all sounds; optionally persist the preference.

        Returns the resulting muted state.
        """
        self._muted = bool(muted)
        self._config.sound_enabled = not self._muted
        self._apply_volume()
        if self._muted and self._ambient is not None:
            try:
                self._ambient.stop()
            except Exception:
                pass
        if persist:
            save_config(self._config)
        return self._muted

    def toggle_mute(self) -> bool:
        """Invert the mute state (the M shortcut); returns new state."""
        return self.set_muted(not self._muted)

    def shutdown(self) -> None:
        """Stop everything (called right before the splash closes)."""
        try:
            if (
                self._fade is not None
                and self._fade.state() == QPropertyAnimation.State.Running
            ):
                self._fade.stop()
        except Exception:
            pass
        for effect in (self._ambient, self._blip, self._confirm):
            if effect is not None:
                try:
                    effect.stop()
                except Exception:
                    pass
