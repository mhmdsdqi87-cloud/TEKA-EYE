"""Matrix-style green terminal rain (lightweight trail renderer).

Technique: instead of drawing every trail glyph each frame, the widget
keeps a persistent backing pixmap. Every rain tick it

1. fades the whole backing store toward black with a translucent fill
   (the classic trail decay trick), then
2. draws only the *head* glyph of each active column at its new row.

Painting cost per frame is therefore one full-screen blit plus one
glyph draw per column (~200 columns at 1080p), independent of trail
length. Glyphs are pre-rendered to cached pixmaps so no text shaping
happens at runtime. The widget also paints a vignette and a soft dark
ellipse behind the logo area so the gold brand stays readable.

CPU budget: ~24 fps on a timer tick; the tick is skipped entirely when
the window is not exposed.
"""
from __future__ import annotations

import random
from typing import Dict, List, Tuple

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from desktop.splash.config import SplashConfig
from desktop.splash.fonts import mono_font
from desktop.splash import palette as pal

CHARSET = "01<>[]{}|/\\=+*#@$%&?!;:^~" + "abcdefhijklmnopqrstuvwxyz" + "0123456789"
HEAD_COLOR = QColor(pal.GREEN_HEAD)
HEAD_COLOR_ALPHA = 235
BODY_COLOR = QColor(pal.GREEN_BRIGHT)
GOLD_HEAD = QColor(pal.GOLD_BRIGHT)
TRAIL_FADE = QColor(0, 0, 0, pal.RAIN_TRAIL_FADE_ALPHA)
GLYPH_PX = 15


class _Column:
    """State of a single rain column."""

    __slots__ = ("x", "row", "speed", "glyph", "gold", "active")

    def __init__(self, x: float) -> None:
        self.x = x
        self.row = -20.0
        self.speed = 6.0
        self.glyph = "0"
        self.gold = False
        self.active = False


class MatrixRain(QWidget):
    """Full-screen matrix rain with cached glyph sprites."""

    def __init__(self, config: SplashConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._config = config
        self._rng = random.Random(0x7ECA)
        self._font = mono_font(GLYPH_PX)
        self._metrics = QFontMetricsF(self._font)
        self._cell_w = max(8.0, self._metrics.horizontalAdvance("M") + 2.0)
        self._cell_h = self._metrics.height() + 3.0
        self._columns: List[_Column] = []
        self._backing: QPixmap | None = None
        self._sprite_cache: Dict[Tuple[str, bool], QPixmap] = {}
        self._accumulator = 0.0
        self._interval = 1.0 / max(1, config.matrix_fps)
        self._level = 0.0          # global brightness 0..1 (set by window)
        self._fade_alpha = pal.RAIN_TRAIL_FADE_ALPHA
        self.setWideBounds()

    # -- setup ------------------------------------------------------------

    def setWideBounds(self) -> None:
        """(Re)build column state for the current widget size."""
        w = max(1, self.width())
        h = max(1, self.height())
        count = int(w / self._cell_w) + 1
        self._columns = [_Column(i * self._cell_w) for i in range(count)]
        active_target = int(len(self._columns) * self._config.matrix_density)
        order = list(range(len(self._columns)))
        self._rng.shuffle(order)
        for idx in order[:active_target]:
            col = self._columns[idx]
            col.active = True
            col.row = self._rng.uniform(-h / self._cell_h, h / self._cell_h)
            col.speed = self._rng.uniform(5.0, 14.0)
            col.gold = self._rng.random() < self._config.gold_column_ratio
            col.glyph = self._rng.choice(CHARSET)
        self._backing = None  # force re-creation at next paint/tick

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.setWideBounds()

    # -- phase control ------------------------------------------------------

    def set_level(self, level: float, fade_alpha: int | None = None) -> None:
        """Set overall rain brightness (0..1) and optional trail fade."""
        self._level = min(1.0, max(0.0, level))
        if fade_alpha is not None:
            self._fade_alpha = int(min(255, max(8, fade_alpha)))

    # -- animation ----------------------------------------------------------

    def tick(self, dt: float) -> None:
        """Advance the simulation at the configured rain fps."""
        if not self.isVisible() or self._level <= 0.0:
            return
        self._accumulator += dt
        if self._accumulator < self._interval:
            return
        self._accumulator -= self._interval
        self._advance(1.0 / max(1, self._config.matrix_fps))
        self.update()

    def _advance(self, dt: float) -> None:
        """Move heads, decay trails, respawn escaped columns."""
        if self._backing is None or self._backing.size() != self.size():
            backing = QPixmap(self.width(), self.height())
            backing.fill(Qt.GlobalColor.black)
            self._backing = backing
        painter = QPainter(self._backing)
        try:
            fade = QColor(0, 0, 0, self._fade_alpha)
            painter.fillRect(self.rect(), fade)
            h = self.height()
            for col in self._columns:
                if not col.active:
                    # rare resurrection keeps density dynamic but cheap
                    if self._rng.random() < 0.003:
                        col.active = True
                        col.row = -self._rng.uniform(0.0, 8.0)
                        col.speed = self._rng.uniform(5.0, 14.0)
                        col.gold = self._rng.random() < self._config.gold_column_ratio
                    continue
                col.row += col.speed * dt
                if self._rng.random() < 0.35:
                    col.glyph = self._rng.choice(CHARSET)
                y = col.row * self._cell_h
                if y - 26.0 > h:  # fully decayed off-screen
                    col.row = -self._rng.uniform(0.0, 14.0)
                    col.speed = self._rng.uniform(5.0, 14.0)
                    col.gold = self._rng.random() < self._config.gold_column_ratio
                    continue
                sprite = self._sprite(col.glyph, col.gold)
                painter.drawPixmap(QPoint(int(col.x), int(y)), sprite)
        finally:
            painter.end()

    # -- sprites -------------------------------------------------------------

    def _sprite(self, glyph: str, gold: bool) -> QPixmap:
        """Return the cached bright glyph sprite for one character."""
        key = (glyph, gold)
        cached = self._sprite_cache.get(key)
        if cached is not None:
            return cached
        pm = QPixmap(self._cell_w + 2, self._cell_h + 2)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        color = QColor(GOLD_HEAD) if gold else QColor(HEAD_COLOR)
        color.setAlpha(HEAD_COLOR_ALPHA)
        p.setPen(color)
        p.setFont(self._font)
        p.drawText(QRectF(0, 0, pm.width(), pm.height()), int(Qt.AlignmentFlag.AlignCenter), glyph)
        p.end()
        self._sprite_cache[key] = pm
        return pm

    # -- painting ------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor(pal.BLACK))
            if self._backing is not None:
                painter.setOpacity(self._level)
                painter.drawPixmap(0, 0, self._backing)
                painter.setOpacity(1.0)
            self._paint_vignette(painter)
        finally:
            painter.end()

    def _paint_vignette(self, painter: QPainter) -> None:
        """Edge darkening plus a readability shadow behind the logo."""
        w, h = self.width(), self.height()
        top = QLinearGradient(0, 0, 0, h * 0.18)
        top.setColorAt(0.0, QColor(0, 0, 0, 150))
        top.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(QRectF(0, 0, w, h * 0.18), top)
        bottom = QLinearGradient(0, h * 0.80, 0, h)
        bottom.setColorAt(0.0, QColor(0, 0, 0, 0))
        bottom.setColorAt(1.0, QColor(0, 0, 0, 170))
        painter.fillRect(QRectF(0, h * 0.80, w, h * 0.20), bottom)
        cx, cy = w * 0.5, h * 0.44
        radius = min(w, h) * 0.34
        grad = QRadialGradient(cx, cy, radius)
        grad.setColorAt(0.0, QColor(0, 0, 0, 185))
        grad.setColorAt(0.72, QColor(0, 0, 0, 110))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPoint(int(cx), int(cy)), int(radius), int(radius))
