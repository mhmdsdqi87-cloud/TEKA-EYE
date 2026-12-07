"""Terminal-style status feed with typewriter reveal and block cursor.

Lines are appended as records and revealed character by character at a
fixed rate, mimicking a boot console. Only the visible window of lines
is painted (at most nine), each with a dim timestamp, green body text
and a colored status token (OK / WARN / FAIL / ONLINE).

``tick`` only schedules a repaint when a new character was revealed or
the cursor blink flipped, so idle periods cost nothing.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Deque, Optional

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

from desktop.splash.fonts import mono_font
from desktop.splash import palette as pal

MAX_LINES = 9
REVEAL_CHARS_PER_SEC = 70.0
CURSOR_BLINK_HZ = 2.2

KIND_COLORS = {
    "boot": pal.GREEN_DIM,
    "info": pal.GREEN_MID,
    "ok": pal.GOLD_BRIGHT,
    "warn": pal.WARN_AMBER,
    "fail": pal.ERROR_RED,
    "online": pal.GREEN_BRIGHT,
    "gold": pal.GOLD_BRIGHT,
}


@dataclass
class FeedLine:
    """One console line with its reveal animation state."""

    stamp: str
    text: str
    kind: str = "info"
    status: str = ""
    revealed: float = 0.0
    done: bool = False

    def full_text(self) -> str:
        """Assemble the rendered line text."""
        return f"{self.stamp}  {self.text}"


@dataclass
class _RevealStats:
    """Bookkeeping to avoid needless repaints."""

    total_revealed: int = 0
    blink_on: bool = True
    changed: bool = False


class TerminalFeed(QWidget):
    """Bottom-left boot console feed."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._lines: Deque[FeedLine] = deque(maxlen=MAX_LINES)
        self._font = mono_font(14)
        self._metrics = QFontMetricsF(self._font)
        self._stats = _RevealStats()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    # -- public API ------------------------------------------------------

    def append(self, stamp: str, text: str, kind: str = "info", status: str = "") -> FeedLine:
        """Queue one line for typewriter reveal; returns the handle."""
        line = FeedLine(stamp=stamp, text=text, kind=kind, status=status)
        self._lines.append(line)
        self._stats.changed = True
        self.update()
        return line

    def append_boot(self, text: str) -> FeedLine:
        """Append a cosmetic boot header line (dim, no status)."""
        return self.append(stamp="[  ------  ]", text=text, kind="boot")

    def begin_step(self, stamp: str, text: str) -> FeedLine:
        """Start a step line; returns the handle finished later."""
        line = FeedLine(stamp=stamp, text=text, kind="info")
        self._lines.append(line)
        self._stats.changed = True
        self.update()
        return line

    def finish_step(self, line: FeedLine, ok: bool, detail: str) -> None:
        """Complete a step: type the detail inline, then pin a token.

        The typewriter continues into ``detail`` (so slow reveals read
        naturally), and the right-aligned OK/FAIL token appears once
        the whole line is revealed.
        """
        suffix = f"  {detail}" if detail else ""
        previous_len = len(line.stamp) + 2 + len(line.text)
        line.text = line.text + suffix
        line.revealed = max(0.0, min(float(previous_len), line.revealed))
        line.done = False
        line.kind = "ok" if ok else "fail"
        line.status = "OK" if ok else "FAIL"
        self._stats.changed = True
        self.update()

    def finish_instant(self, line: FeedLine) -> None:
        """Reveal a pending line completely (skip path)."""
        line.revealed = float(len(line.full_text()))
        line.done = True
        self._stats.changed = True
        self.update()

    def reveal_all_instant(self) -> None:
        """Reveal every pending line completely (preview/skip paths)."""
        for line in self._lines:
            if not line.done:
                self.finish_instant(line)

    def clear(self) -> None:
        """Drop all lines (used on skip)."""
        self._lines.clear()
        self._stats.changed = True
        self.update()

    # -- animation ---------------------------------------------------------

    def tick(self, dt: float) -> None:
        """Advance typewriter reveals and cursor blink."""
        if not self.isVisible():
            return
        advanced = 0
        for line in self._lines:
            if line.done:
                continue
            line.revealed = min(
                float(len(line.full_text())),
                line.revealed + REVEAL_CHARS_PER_SEC * dt,
            )
            advanced += 1
            if line.revealed >= len(line.full_text()):
                line.done = True
        blink = int(self._blink_phase() * CURSOR_BLINK_HZ * 2.0) % 2 == 0
        if advanced or blink != self._stats.blink_on:
            self._stats.blink_on = blink
            self._stats.changed = True
        if self._stats.changed:
            self._stats.changed = False
            self.update()

    def _blink_phase(self) -> float:
        """Monotonic seconds (cursor clock)."""
        return time.monotonic() % 1000.0

    # -- painting -----------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            painter.setFont(self._font)
            lh = self._metrics.height() + 4.0
            visible = list(self._lines)[-MAX_LINES:]
            y = self.height() - lh * len(visible) - 2.0
            for line in visible:
                self._paint_line(painter, line, QRectF(0, y, self.width(), lh))
                y += lh
            self._paint_cursor(painter, lh)
        finally:
            painter.end()

    def _paint_line(self, painter: QPainter, line: FeedLine, rect: QRectF) -> None:
        """Draw one revealed line: stamp, body, status token."""
        full = line.full_text()
        shown = full[: max(0, int(line.revealed))]
        stamp, sep, body = shown.partition("  ")
        stamp_w = self._metrics.horizontalAdvance(line.stamp + "  ")
        x = 0.0
        painter.setPen(QColor(pal.GREEN_FAINT if line.kind == "boot" else pal.GREEN_DIM))
        painter.drawText(QRectF(x, rect.y(), stamp_w, rect.height()), int(Qt.AlignmentFlag.AlignVCenter), line.stamp if sep else shown)
        if not sep:
            return
        x += stamp_w
        body_color = QColor(KIND_COLORS.get(line.kind, pal.GREEN_MID))
        painter.setPen(body_color)
        max_body_w = self.width() - x - self._metrics.horizontalAdvance(line.status) - 14.0
        elided = self._metrics.elidedText(body, Qt.TextElideMode.ElideRight, max(0.0, max_body_w))
        painter.drawText(QRectF(x, rect.y(), self.width() - x, rect.height()), int(Qt.AlignmentFlag.AlignVCenter), elided)
        if line.status and line.done:
            color = QColor(KIND_COLORS.get(line.kind, pal.GOLD_BRIGHT))
            painter.setPen(color)
            painter.drawText(
                QRectF(0, rect.y(), self.width() - 4.0, rect.height()),
                int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                line.status,
            )

    def _paint_cursor(self, painter: QPainter, lh: float) -> None:
        """Blinking block cursor after the newest line."""
        if not self._stats.blink_on or not self._lines:
            return
        line = self._lines[-1]
        full = line.full_text()
        shown = full[: max(0, int(line.revealed))]
        stamp_part = shown[: len(line.stamp) + 2]
        body_part = shown[len(stamp_part):]
        x = min(self.width() - 8.0, self._metrics.horizontalAdvance(stamp_part) + self._metrics.horizontalAdvance(body_part) + 2.0)
        y = self.height() - lh - 2.0
        pen = QPen(QColor(pal.GREEN_BRIGHT))
        pen.setWidthF(8.0)
        painter.setPen(pen)
        painter.drawLine(int(x), int(y + 2.0), int(x), int(y + lh - 2.0))
