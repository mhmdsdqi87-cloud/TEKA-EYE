"""Slim gold progress bar with a smoothed display value.

The worker reports the *genuine* completed-step ratio; this widget
eases its displayed value toward the target every tick so the bar
feels cinematic without ever overshooting the real progress.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from desktop.splash.fonts import mono_font
from desktop.splash import palette as pal

TRACK_ALPHA = 70
SMOOTH_RATE = 6.0  # exponential approach factor per second


class SlimProgress(QWidget):
    """Bottom progress strip: step label, gold line, percentage."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._target = 0.0
        self._display = 0.0
        self._label = ""
        self._font = mono_font(12)
        self._metrics = QFontMetricsF(self._font)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    # -- public API --------------------------------------------------------

    def set_target(self, fraction: float) -> None:
        """Set the real progress target (0..1)."""
        self._target = min(1.0, max(0.0, fraction))

    def set_label(self, text: str) -> None:
        """Set the current step label shown left of the bar."""
        if text != self._label:
            self._label = text
            self.update()

    # -- animation ----------------------------------------------------------

    def tick(self, dt: float) -> None:
        """Ease the displayed value toward the target."""
        if not self.isVisible():
            return
        diff = self._target - self._display
        if abs(diff) < 0.0005:
            if self._display != self._target:
                self._display = self._target
                self.update()
            return
        self._display += diff * min(1.0, SMOOTH_RATE * dt)
        self.update()

    # -- painting -------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setFont(self._font)
            text_h = self._metrics.height()
            line_y = self.height() - text_h - 10.0
            margin_x = 2.0
            bar_w = self.width() - margin_x * 2
            # label (left) and percentage (right)
            painter.setPen(QColor(pal.TEXT_DIM))
            painter.drawText(
                QRectF(margin_x, line_y + 10.0, bar_w * 0.7, text_h),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                self._label.upper(),
            )
            pct_text = f"{self._display * 100.0:05.1f}%"
            painter.setPen(QColor(pal.GOLD_BRIGHT))
            painter.drawText(
                QRectF(margin_x, line_y + 10.0, bar_w, text_h),
                int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                pct_text,
            )
            # track
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(pal.tint(pal.TEXT, 26))
            painter.drawRoundedRect(QRectF(margin_x, line_y, bar_w, 3.0), 1.5, 1.5)
            # fill
            fill_w = bar_w * self._display
            if fill_w > 0.5:
                grad = QLinearGradient(margin_x, 0, margin_x + fill_w, 0)
                grad.setColorAt(0.0, QColor(pal.GOLD_DIM))
                grad.setColorAt(1.0, QColor(pal.GOLD_BRIGHT))
                painter.setBrush(QColor(pal.GOLD_DIM))
                painter.drawRoundedRect(QRectF(margin_x, line_y, fill_w, 3.0), 1.5, 1.5)
                # brighter fill core and glow tip
                painter.setPen(QPen(QColor(pal.GOLD_BRIGHT), 1.0))
                painter.drawLine(int(margin_x), int(line_y + 1.2), int(margin_x + fill_w), int(line_y + 1.2))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(pal.GOLD_GLOW))
                painter.drawEllipse(QRectF(margin_x + fill_w - 3.0, line_y - 1.5, 6.0, 6.0))
            # end caps
            painter.setBrush(pal.tint(pal.GOLD_DIM, TRACK_ALPHA))
            painter.drawRect(QRectF(margin_x - 2.0, line_y - 2.0, 2.0, 7.0))
            painter.drawRect(QRectF(self.width() - margin_x, line_y - 2.0, 2.0, 7.0))
        finally:
            painter.end()
