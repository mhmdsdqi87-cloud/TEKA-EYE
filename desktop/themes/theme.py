"""TEKA EYE visual theme: palette constants and the Qt stylesheet builder.

The palette is a professional dark charcoal base with brushed-gold
accents. All UI strings are plain ASCII; no emoji glyphs are used.
"""
from __future__ import annotations

from string import Template

DEEP_BLACK = "#080808"
PANEL = "#171717"
PANEL_RAISED = "#1F1F1F"
PANEL_BORDER = "#2A2A2A"
GOLD = "#C9A34A"
GOLD_BRIGHT = "#E8C878"
GOLD_DIM = "#8A743B"
TEXT = "#F3F3F3"
TEXT_DIM = "#929292"
ERROR = "#D9534F"
ERROR_BRIGHT = "#E4625E"
SUCCESS = "#5BBF83"
FONT_FAMILY = "Segoe UI"

_QSS_TEMPLATE = Template("""
QMainWindow, QWidget {
    background-color: $deep_black;
    color: $text;
    font-family: "$font_family";
    font-size: 13px;
}
QLabel#brandTitle {
    font-size: 22px;
    font-weight: 600;
    letter-spacing: 3px;
    color: $gold;
}
QLabel#brandSubtitle {
    color: $text_dim;
    font-size: 11px;
    letter-spacing: 1px;
}
QLabel#statusLabel {
    color: $text_dim;
    font-size: 12px;
}
QLabel#cardTitle {
    color: $text_dim;
    font-size: 11px;
    letter-spacing: 1px;
}
QLabel#cardValue {
    color: $text;
    font-size: 24px;
    font-weight: 600;
}
QPushButton {
    background-color: $gold;
    color: #101010;
    border: none;
    border-radius: 4px;
    padding: 8px 18px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: $gold_bright;
}
QPushButton:pressed {
    background-color: $gold_dim;
}
QPushButton:disabled {
    background-color: $panel_border;
    color: $text_dim;
}
QPushButton#emergencyButton {
    background-color: $error;
    color: $text;
    padding: 12px 24px;
    font-size: 14px;
    letter-spacing: 1px;
}
QPushButton#emergencyButton:hover {
    background-color: $error_bright;
}
QProgressBar {
    background-color: $panel;
    border: 1px solid $panel_border;
    border-radius: 4px;
    text-align: center;
    color: $text;
    height: 16px;
}
QProgressBar::chunk {
    background-color: $gold;
    border-radius: 3px;
}
QFrame#statCard {
    background-color: $panel;
    border: 1px solid $panel_border;
    border-radius: 8px;
}
QTabWidget::pane {
    border: 1px solid $panel_border;
    border-radius: 4px;
    background: $panel;
}
QTabBar::tab {
    background: $panel;
    color: $text_dim;
    padding: 8px 20px;
    border: 1px solid $panel_border;
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}
QTabBar::tab:selected {
    color: $gold;
    background: $panel_raised;
}
QTableWidget {
    background: $panel;
    alternate-background-color: $panel_raised;
    gridline-color: $panel_border;
    border: 1px solid $panel_border;
    color: $text;
}
QHeaderView::section {
    background: $panel_raised;
    color: $text_dim;
    padding: 6px;
    border: none;
    border-bottom: 1px solid $gold_dim;
}
QListWidget {
    background: $panel;
    border: 1px solid $panel_border;
    color: $text;
}
QScrollBar:vertical {
    background: $deep_black;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: $gold_dim;
    border-radius: 5px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar:horizontal {
    background: $deep_black;
    height: 10px;
    margin: 0;
}
QScrollBar::handle:horizontal {
    background: $gold_dim;
    border-radius: 5px;
    min-width: 24px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
QToolTip {
    background: $panel_raised;
    color: $text;
    border: 1px solid $gold_dim;
}
""")


def build_qss() -> str:
    """Return the dark-gold stylesheet for the host console window."""
    return _QSS_TEMPLATE.substitute(
        deep_black=DEEP_BLACK,
        panel=PANEL,
        panel_raised=PANEL_RAISED,
        panel_border=PANEL_BORDER,
        gold=GOLD,
        gold_bright=GOLD_BRIGHT,
        gold_dim=GOLD_DIM,
        text=TEXT,
        text_dim=TEXT_DIM,
        error=ERROR,
        error_bright=ERROR_BRIGHT,
        success=SUCCESS,
        font_family=FONT_FAMILY,
    )
