"""Eye stage: TEKA EYE logo with scan reticle and glitch reveals.

Layers painted per frame (all precomputed sprites where possible):

1. pulsing gold glow sprite behind the logo
2. the bundled logo (or a vector fallback eye when the asset is not
   shipped) revealed with an "eyelid" clip during the REVEAL phase
3. glitch bursts: tinted channel offsets + one shifted slice
4. rotating dashed reticle ring, 30-degree tick marks, a rotating
   conic sweep wedge, and four corner brackets
5. a horizontal scan line ping-ponging across the logo during SCAN
6. IRIS SCAN percentage / IRIS MATCH captions

Everything is drawn with QPainter primitives and cached pixmaps; there
are no blur effects or per-frame image filters.
"""
from __future__ import annotations

import math
import random
from typing import Optional

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QLinearGradient,
)
from PySide6.QtWidgets import QWidget

from desktop.splash import assets as splash_assets
from desktop.splash import palette as pal
from desktop.splash.config import SplashConfig
from desktop.splash.fonts import mono_font
from desktop.splash.timeline import Phase
from desktop.splash.widgets.glitch import GlitchController, slice_shift, tinted_variant


class EyeStage(QWidget):
    """Logo + futuristic iris-scan animation."""

    def __init__(self, config: SplashConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._config = config
        self._rng = random.Random(0x1D3A)
        self._phase = Phase.IDLE
        self._phase_p = 0.0
        self._t = 0.0
        self._scan_percent: Optional[float] = None
        self._matched = False
        self._glitch = GlitchController(every=5.0, jitter=2.0, duration=0.20)
        self._logo: Optional[QPixmap] = None
        self._logo_gold: Optional[QPixmap] = None
        self._logo_green: Optional[QPixmap] = None
        self._glow: Optional[QPixmap] = None
        self._logo_rect = QRect(0, 0, 1, 1)
        self._center = QPointF(0, 0)
        self._was_reveal = False

    # -- geometry / sprites -------------------------------------------------

    def _rebuild(self) -> None:
        """Recompute layout, load/scale logo, pre-tint glitch variants."""
        w = max(1, self.width())
        h = max(1, self.height())
        size = min(420.0, max(180.0, min(w, h) * 0.34))
        side = int(size)
        self._center = QPointF(w * 0.5, h * 0.44)
        self._logo_rect = QRect(
            int(self._center.x() - side / 2),
            int(self._center.y() - side / 2),
            side,
            side,
        )
        source = splash_assets.logo_path()
        logo: QPixmap
        if source is not None:
            loaded = QPixmap(str(source))
            if not loaded.isNull():
                logo = loaded.scaled(
                    side, side,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            else:
                logo = self._vector_logo(side)
        else:
            logo = self._vector_logo(side)
        self._logo = logo
        self._logo_gold = tinted_variant(logo, pal.GOLD, 200)
        self._logo_green = tinted_variant(logo, pal.GREEN_MID, 170)
        glow_side = int(side * 1.9)
        self._glow = self._make_glow(glow_side)

    def _make_glow(self, side: int) -> QPixmap:
        """Gold radial glow sprite rendered once."""
        pm = QPixmap(side, side)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        grad = QRadialGradient(side / 2, side / 2, side / 2)
        grad.setColorAt(0.0, pal.tint(pal.GOLD, 70))
        grad.setColorAt(0.35, pal.tint(pal.GOLD_DIM, 34))
        grad.setColorAt(1.0, pal.tint(pal.BLACK, 0))
        p.fillRect(pm.rect(), QBrush(grad))
        p.end()
        return pm

    def _vector_logo(self, side: int) -> QPixmap:
        """Vector fallback eye when the bundled logo is unavailable."""
        pm = QPixmap(side, side)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(side)
        stroke = QPen(QColor(pal.GOLD), w * 0.052)
        stroke.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(stroke)
        p.setBrush(Qt.BrushStyle.NoBrush)
        upper = QPainterPath()
        upper.moveTo(w * 0.06, w * 0.56)
        upper.quadTo(w * 0.50, w * 0.02, w * 0.94, w * 0.50)
        p.drawPath(upper)
        lower = QPainterPath()
        lower.moveTo(w * 0.06, w * 0.56)
        lower.quadTo(w * 0.52, w * 1.02, w * 0.94, w * 0.50)
        p.drawPath(lower)
        cx, cy = w * 0.50, w * 0.50
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#050505"))
        p.drawEllipse(QPointF(cx, cy), w * 0.21, w * 0.21)
        p.setBrush(QColor(pal.GOLD_DIM))
        p.drawEllipse(QPointF(cx, cy), w * 0.165, w * 0.165)
        p.setBrush(QColor(pal.BLACK))
        p.drawEllipse(QPointF(cx, cy), w * 0.115, w * 0.115)
        grad = QRadialGradient(cx - w * 0.03, cy - w * 0.04, w * 0.12)
        grad.setColorAt(0.0, QColor(pal.GOLD_BRIGHT))
        grad.setColorAt(1.0, QColor(pal.GOLD_DIM))
        p.setBrush(QBrush(grad))
        p.drawEllipse(QPointF(cx, cy), w * 0.085, w * 0.085)
        p.end()
        return pm

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._rebuild()

    # -- state from the window ------------------------------------------------

    def set_context(self, phase: Phase, phase_progress: float, t: float) -> None:
        """Receive the cinematic phase context each frame."""
        if phase == Phase.REVEAL and not self._was_reveal:
            self._glitch.trigger(t, 0.55)  # hard glitch-in at the reveal cut
        self._was_reveal = phase == Phase.REVEAL
        self._phase = phase
        self._phase_p = phase_progress
        self._t = t

    def set_scan_percent(self, pct: Optional[float]) -> None:
        """Update the IRIS SCAN caption percentage (None hides it)."""
        self._scan_percent = pct

    def set_matched(self, matched: bool) -> None:
        """Flag the IRIS MATCH lock-in state."""
        self._matched = matched

    # -- animation ---------------------------------------------------------------

    def tick(self, dt: float) -> None:
        """Advance glitch scheduling and request a repaint."""
        if not self.isVisible():
            return
        self._glitch.tick(self._t)
        self.update()

    # -- painting ------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        if self._logo is None or self._logo.isNull():
            return
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            visible = self._phase in (Phase.REVEAL, Phase.SCAN, Phase.LOCK, Phase.COMPLETE, Phase.HANDOFF)
            if not visible:
                return
            self._paint_glow(painter)
            self._paint_logo(painter)
            if self._config.scan_enabled:
                self._paint_reticle(painter)
                self._paint_scan_line(painter)
            self._paint_brackets(painter)
            self._paint_caption(painter)
        finally:
            painter.end()

    def _paint_glow(self, painter: QPainter) -> None:
        """Pulsing gold halo behind the logo."""
        if self._glow is None:
            return
        pulse = 0.72 + 0.28 * math.sin(self._t * 2.4)
        side = self._glow.width()
        painter.save()
        painter.setOpacity(0.55 * pulse)
        painter.drawPixmap(
            self._logo_rect.adjusted(-side // 4, -side // 4, side // 4, side // 4).topLeft(),
            self._glow,
        )
        painter.restore()

    def _paint_logo(self, painter: QPainter) -> None:
        """Eyelid-clipped logo with glitch variants during bursts."""
        rect = self._logo_rect
        glitching = self._config.glitch_enabled and self._glitch.active(self._t)
        painter.save()
        if self._phase == Phase.REVEAL:
            lid = pal.ease_out_cubic(self._phase_p)
            half = int(rect.height() * lid / 2)
            clip = QRect(rect.x(), self._center.y() - half, rect.width(), half * 2)
            painter.setClipRect(clip)
        if glitching:
            intensity = self._glitch.intensity(self._t)
            shift = int(2 + 5 * intensity)
            if self._logo_gold is not None:
                painter.drawPixmap(rect.topLeft() + QPoint(-shift, 0), self._logo_gold)
            if self._logo_green is not None:
                painter.drawPixmap(rect.topLeft() + QPoint(shift, 0), self._logo_green)
            rng = self._rng
            slice_shift(painter, self._logo, rect, rng.randint(-6, 6), rng)
        else:
            painter.drawPixmap(rect.topLeft(), self._logo)
        painter.restore()
        if self._matched and self._phase == Phase.LOCK:
            flash = math.sin(self._phase_p * math.pi)
            painter.save()
            # soft radial bloom instead of a hard rectangle fill
            painter.setOpacity(0.55 * flash)
            if self._glow is not None:
                side = self._glow.width()
                painter.drawPixmap(
                    self._logo_rect.adjusted(-side // 4, -side // 4, side // 4, side // 4).topLeft(),
                    self._glow,
                )
            # thin bright border ring
            painter.setOpacity(min(1.0, 0.85 * flash))
            painter.setPen(QPen(QColor(pal.GOLD_BRIGHT), 2.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self._logo_rect.adjusted(-3, -3, 3, 3))
            painter.restore()

    def _paint_reticle(self, painter: QPainter) -> None:
        """Rotating dashed ring + ticks + conic sweep wedge."""
        cx, cy = self._center.x(), self._center.y()
        radius = self._logo_rect.width() * 0.62
        draw_in = 1.0
        if self._phase == Phase.REVEAL:
            draw_in = pal.ease_out_cubic(self._phase_p)
        elif self._phase == Phase.LOCK:
            draw_in = 1.0
        span = int(360 * 16 * draw_in)
        orbit = (self._t * 14.0) % 360.0
        painter.save()
        painter.translate(cx, cy)
        # dashed outer ring, slow orbit
        pen = QPen(pal.tint(pal.GOLD, pal.RETICLE_ALPHA))
        pen.setWidthF(1.4)
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setDashPattern([4.0, 6.0])
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(-radius, -radius, radius * 2, radius * 2), int(orbit * 16), span)
        # 30-degree tick marks
        pen = QPen(pal.tint(pal.GOLD_DIM, 120))
        pen.setWidthF(1.2)
        painter.setPen(pen)
        for i in range(12):
            angle = math.radians(i * 30.0 + orbit)
            x1, y1 = math.cos(angle) * (radius - 5), math.sin(angle) * (radius - 5)
            x2, y2 = math.cos(angle) * (radius + 7), math.sin(angle) * (radius + 7)
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        # rotating conic sweep wedge
        if self._phase in (Phase.SCAN, Phase.LOCK):
            lead = (self._t * 82.0) % 360.0
            wedge = QPainterPath()
            wedge.moveTo(0, 0)
            wedge.arcTo(QRectF(-radius, -radius, radius * 2, radius * 2), lead, -42.0)
            grad = QConicalGradient(0, 0, lead)
            grad.setColorAt(0.0, pal.tint(pal.GOLD, 60))
            grad.setColorAt(0.12, pal.tint(pal.GOLD, 12))
            grad.setColorAt(1.0, pal.tint(pal.GOLD, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(grad))
            painter.drawPath(wedge)
            # bright leading arc
            pen = QPen(pal.tint(pal.GOLD_BRIGHT, 130))
            pen.setWidthF(2.0)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(
                QRectF(-radius, -radius, radius * 2, radius * 2),
                int(lead * 16), -128,
            )
        painter.restore()

    def _paint_scan_line(self, painter: QPainter) -> None:
        """Horizontal scan line sweeping the logo during SCAN/LOCK."""
        if self._phase not in (Phase.SCAN, Phase.LOCK):
            return
        rect = self._logo_rect
        if self._phase == Phase.SCAN:
            frac = pal.ease_in_out(self._phase_p)
            y = rect.y() + rect.height() * frac
        else:
            y = rect.y() + rect.height() * 0.5
        width = rect.width() * 1.16
        x = self._center.x() - width / 2
        band = QLinearGradient(x, y - 24, x, y)
        band.setColorAt(0.0, pal.tint(pal.GREEN_MID, 0))
        band.setColorAt(1.0, pal.tint(pal.GREEN_MID, 46))
        painter.fillRect(QRectF(x, y - 24, width, 24), band)
        line = QLinearGradient(x, y, x + width, y)
        line.setColorAt(0.0, pal.tint(pal.GREEN_BRIGHT, 0))
        line.setColorAt(0.5, pal.tint(pal.GREEN_HEAD, pal.SCAN_LINE_ALPHA))
        line.setColorAt(1.0, pal.tint(pal.GREEN_BRIGHT, 0))
        painter.fillRect(QRectF(x, y - 1, width, 2.2), line)

    def _paint_brackets(self, painter: QPainter) -> None:
        """Corner brackets; contract onto the logo at the lock phase."""
        pad = self._logo_rect.width() * 0.14
        if self._phase == Phase.LOCK:
            pad *= 1.0 - 0.45 * pal.ease_out_back(self._phase_p)
        rect = self._logo_rect.adjusted(int(-pad), int(-pad), int(pad), int(pad))
        arm = max(10, int(rect.width() * 0.10))
        color = QColor(pal.GOLD_BRIGHT) if self._phase == Phase.LOCK else pal.tint(pal.GOLD, 165)
        pen = QPen(color, 2.2)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        x1, y1 = rect.x(), rect.y()
        x2, y2 = rect.right(), rect.bottom()
        painter.drawLine(x1, y1, x1 + arm, y1)
        painter.drawLine(x1, y1, x1, y1 + arm)
        painter.drawLine(x2 - arm, y1, x2, y1)
        painter.drawLine(x2, y1, x2, y1 + arm)
        painter.drawLine(x1, y2 - arm, x1, y2)
        painter.drawLine(x1, y2, x1 + arm, y2)
        painter.drawLine(x2 - arm, y2, x2, y2)
        painter.drawLine(x2, y2 - arm, x2, y2)

    def _paint_caption(self, painter: QPainter) -> None:
        """IRIS SCAN percentage and IRIS MATCH captions."""
        if self._phase not in (Phase.SCAN, Phase.LOCK):
            return
        font = mono_font(max(12, int(self._logo_rect.width() * 0.058)), bold=True)
        metrics = QFontMetricsF(font)
        painter.setFont(font)
        y = self._logo_rect.bottom() + metrics.height() * 1.5
        if self._phase == Phase.SCAN:
            pct = self._scan_percent if self._scan_percent is not None else 0.0
            prefix = "IRIS SCAN   "
            text_value = f"{pct:5.1f}%"
            pw = metrics.horizontalAdvance(prefix)
            x0 = self._center.x() - (pw + metrics.horizontalAdvance(text_value)) / 2
            painter.setPen(QColor(pal.GREEN_DIM))
            painter.drawText(QPointF(x0, y), prefix)
            painter.setPen(QColor(pal.GREEN_BRIGHT))
            painter.drawText(QPointF(x0 + pw, y), text_value)
        else:
            text = "IRIS MATCH"
            tw = metrics.horizontalAdvance(text)
            alpha = int(150 + 105 * math.sin(self._phase_p * math.pi))
            painter.setPen(pal.tint(pal.GOLD_BRIGHT, alpha))
            painter.drawText(QPointF(self._center.x() - tw / 2, y), text)
