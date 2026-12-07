"""Dashboard widget: stat cards fed by host metrics snapshots.

The widget is styled by the application-wide stylesheet produced by
desktop.themes.theme.build_qss() (see the #statCard, #cardTitle and
#cardValue rules); it needs no stylesheet of its own.
"""
from __future__ import annotations

from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QProgressBar, QVBoxLayout, QWidget


def _format_uptime(seconds: float) -> str:
    """Format an uptime in seconds as a short human-readable string."""
    total_minutes = int(max(seconds, 0) // 60)
    days, remainder = divmod(total_minutes, 1440)
    hours, minutes = divmod(remainder, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


class StatCard(QFrame):
    """A single metric card with title, value, and optional progress bar."""

    def __init__(self, title: str, show_progress: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)
        self._title_label = QLabel(title)
        self._title_label.setObjectName("cardTitle")
        self._value_label = QLabel("--")
        self._value_label.setObjectName("cardValue")
        layout.addWidget(self._title_label)
        layout.addWidget(self._value_label)
        self._progress: QProgressBar | None = None
        if show_progress:
            self._progress = QProgressBar()
            self._progress.setRange(0, 100)
            layout.addWidget(self._progress)

    def set_value(self, text: str) -> None:
        """Set the displayed value text."""
        self._value_label.setText(text)

    def set_progress(self, percent: float) -> None:
        """Clamp and display a 0-100 percent value (no-op without a bar)."""
        if self._progress is not None:
            self._progress.setValue(int(max(0.0, min(percent, 100.0))))


class Dashboard(QWidget):
    """Two-by-two grid of CPU, memory, uptime, and device stat cards."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(12, 12, 12, 12)
        grid.setSpacing(12)
        self._cpu_card = StatCard("CPU LOAD", show_progress=True)
        self._memory_card = StatCard("MEMORY", show_progress=True)
        self._uptime_card = StatCard("HOST UPTIME")
        self._devices_card = StatCard("PAIRED DEVICES")
        grid.addWidget(self._cpu_card, 0, 0)
        grid.addWidget(self._memory_card, 0, 1)
        grid.addWidget(self._uptime_card, 1, 0)
        grid.addWidget(self._devices_card, 1, 1)

    def update_metrics(self, metrics: dict) -> None:
        """Refresh card values from a core.system_monitor snapshot.

        Named update_metrics (not update) deliberately, to avoid
        shadowing QWidget.update, the Qt repaint slot.
        """
        cpu = metrics.get("cpu") or {}
        memory = metrics.get("memory") or {}
        cpu_percent = float(cpu.get("percent") or 0.0)
        self._cpu_card.set_progress(cpu_percent)
        self._cpu_card.set_value(f"{cpu_percent:.1f}%")
        memory_percent = float(memory.get("percent") or 0.0)
        self._memory_card.set_progress(memory_percent)
        self._memory_card.set_value(f"{memory_percent:.1f}%")
        uptime = float(metrics.get("uptime_seconds") or 0.0)
        self._uptime_card.set_value(_format_uptime(uptime))
        device_count = metrics.get("device_count", len(metrics.get("devices") or []))
        self._devices_card.set_value(str(device_count))
