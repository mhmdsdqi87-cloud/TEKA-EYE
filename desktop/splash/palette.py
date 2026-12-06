"""INIT SEQUENCE palette: the host theme plus Matrix-green accents.

Gold values mirror ``desktop.themes.theme`` so the splash hands off to
the console without a color jump. The green ramp is the terminal layer
identity; it always sits behind the gold brand elements.
"""
from __future__ import annotations

from PySide6.QtGui import QColor

BLACK = "#000000"          # splash background is pure black
DEEP_BLACK = "#080808"     # matches the console theme
GOLD = "#C9A34A"
GOLD_BRIGHT = "#E8C878"
GOLD_DIM = "#8A743B"
GOLD_GLOW = "#F7E2A8"
TEXT = "#F3F3F3"
TEXT_DIM = "#929292"

# Matrix terminal green ramp (head -> tail)
GREEN_HEAD = "#D8FFE0"
GREEN_BRIGHT = "#7DFF9E"
GREEN_MID = "#2FBF5F"
GREEN_DIM = "#1C6B38"
GREEN_FAINT = "#0D2E1A"

AMBER = "#FFB454"          # warm highlight for values in the feed
ERROR_RED = "#E4625E"
WARN_AMBER = "#D9A24A"

# Alpha helpers as 0-255 ints for QColor constructors
RAIN_TRAIL_FADE_ALPHA = 34   # per-frame fade of the rain backing store
SCAN_LINE_ALPHA = 170
RETICLE_ALPHA = 150


def tint(hex_color: str, alpha_value: int) -> QColor:
    """Build a QColor from a hex string with an explicit alpha (0-255)."""
    color = QColor(hex_color)
    color.setAlpha(int(min(255, max(0, alpha_value))))
    return color


def ease_out_cubic(t: float) -> float:
    """Smooth acceleration curve for reveals (t in 0..1)."""
    t = min(1.0, max(0.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_in_out(t: float) -> float:
    """Symmetric smoothstep for ping-pong sweeps (t in 0..1)."""
    t = min(1.0, max(0.0, t))
    if t < 0.5:
        return 2.0 * t * t
    return 1.0 - (1.0 - t) ** 2 / 2.0


def ease_out_back(t: float) -> float:
    """Slight overshoot for bracket lock-in (t in 0..1)."""
    t = min(1.0, max(0.0, t))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * (t - 1.0) ** 3 + c1 * (t - 1.0) ** 2
