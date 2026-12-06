"""Glitch effects: timing controller and tinted channel-split sprites.

The RGB-split is done by pre-tinting the logo pixmap once (three
silhouette variants) and offsetting them for a few frames - no
per-frame image processing, just three extra pixmap draws during the
rare glitch windows. The slice-shift helper displaces one horizontal
band of a pixmap for classic tearing.
"""
from __future__ import annotations

import random
from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap


class GlitchController:
    """Schedules short glitch bursts on a random cadence."""

    def __init__(self, every: float = 5.5, jitter: float = 2.5,
                 duration: float = 0.18, seed: int = 0xC1B3) -> None:
        self._rng = random.Random(seed)
        self._every = every
        self._jitter = jitter
        self._duration = duration
        self._until = -1.0
        self._next = self._schedule(1.5)

    def _schedule(self, t: float) -> float:
        return t + self._every + self._rng.uniform(-self._jitter, self._jitter)

    def trigger(self, t: float, duration: float | None = None) -> None:
        """Start a glitch burst immediately (e.g. the logo reveal)."""
        self._until = t + (duration if duration is not None else self._duration)

    def tick(self, t: float) -> None:
        """Advance the scheduler."""
        if t >= self._next:
            self.trigger(t)
            self._next = self._schedule(t)

    def active(self, t: float) -> bool:
        """True while a burst is running."""
        return t <= self._until

    def intensity(self, t: float) -> float:
        """Burst intensity 0..1 (decays across the burst)."""
        if not self.active(t):
            return 0.0
        remaining = self._until - t
        return max(0.0, min(1.0, remaining / self._duration))


def tinted_variant(source: QPixmap, color_hex: str, alpha: int = 255) -> QPixmap:
    """Return a single-color silhouette of ``source`` (for RGB splits)."""
    out = QPixmap(source.size())
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    try:
        painter.drawPixmap(0, 0, source)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        color = QColor(color_hex)
        color.setAlpha(alpha)
        painter.fillRect(source.rect(), color)
    finally:
        painter.end()
    return out


def slice_shift(
    painter: QPainter,
    pixmap: QPixmap,
    rect: QRect,
    shift_px: int,
    rng: random.Random,
) -> None:
    """Draw ``pixmap`` with one random horizontal band displaced."""
    painter.drawPixmap(rect.topLeft(), pixmap)
    if shift_px == 0 or pixmap.height() < 8:
        return
    band_h = max(3, int(pixmap.height() * 0.12))
    y = rng.randint(0, max(0, pixmap.height() - band_h))
    band = pixmap.copy(QRect(0, y, pixmap.width(), band_h))
    offset = QPoint(rect.x() + shift_px, rect.y() + y)
    painter.drawPixmap(offset, band)


def maybe_seed(rng: Optional[random.Random] = None) -> random.Random:
    """Return a provided or freshly seeded RNG (test convenience)."""
    return rng or random.Random()
