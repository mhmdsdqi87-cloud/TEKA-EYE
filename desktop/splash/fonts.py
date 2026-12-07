"""Font helpers for the INIT SEQUENCE widgets."""
from __future__ import annotations

from PySide6.QtGui import QFont

MONO_FAMILIES = [
    "Cascadia Mono",      # modern Windows terminal font
    "Consolas",           # classic Windows mono
    "DejaVu Sans Mono",   # Linux fallback (sandbox/offscreen preview)
    "Courier New",
]
DISPLAY_FAMILIES = ["Segoe UI", "Inter", "DejaVu Sans", "Arial"]


def mono_font(pixel_size: int, bold: bool = False) -> QFont:
    """Fixed-width font with graceful cross-platform fallbacks."""
    font = QFont()
    font.setFamilies(MONO_FAMILIES)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setPixelSize(pixel_size)
    font.setBold(bold)
    font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 104.0)
    return font


def display_font(pixel_size: int, bold: bool = False, spacing_px: float = 0.0) -> QFont:
    """Brand display font (Segoe UI stack)."""
    font = QFont()
    font.setFamilies(DISPLAY_FAMILIES)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    font.setPixelSize(pixel_size)
    font.setBold(bold)
    if spacing_px:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing_px)
    return font
