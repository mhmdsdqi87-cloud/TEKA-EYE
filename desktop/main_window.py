"""PySide6 main window shell for the TEKA EYE host console.

Layout: brand header, live status row (server address, LAN state,
session count), a dashboard tab fed by core.system_monitor every two
seconds, a sessions tab, and a red emergency disconnect button that
invokes the host kill-switch callback.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtGui import QCloseEvent
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from desktop.dashboard import Dashboard
from desktop.themes.theme import build_qss


class MainWindow(QMainWindow):
    """Host console window: status row, dashboard, sessions, emergency."""

    REFRESH_INTERVAL_MS = 2000

    # Thread-safe bridges: the FastAPI worker thread emits these and Qt
    # delivers them as queued invocations on the GUI thread.
    sessionsChanged = Signal(list)
    captureChanged = Signal(bool)

    def __init__(
        self,
        metrics_provider: Optional[Callable[[], dict]] = None,
        emergency_callback: Optional[Callable[[], None]] = None,
        on_shutdown: Optional[Callable[[], None]] = None,
        server_address: str = "127.0.0.1:8787",
        lan_allowed: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("TEKA EYE - Host Console")
        self.resize(940, 620)
        self._metrics_provider = metrics_provider
        self._emergency_callback = emergency_callback
        self._on_shutdown = on_shutdown
        self.sessionsChanged.connect(self.set_sessions)
        self.captureChanged.connect(self._set_capture_state)

        self.setStyleSheet(build_qss())
        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        brand = QLabel("TEKA EYE")
        brand.setObjectName("brandTitle")
        subtitle = QLabel("LOCAL COMPUTER CONTROL CONSOLE")
        subtitle.setObjectName("brandSubtitle")
        layout.addWidget(brand)
        layout.addWidget(subtitle)

        status_row = QHBoxLayout()
        self._server_label = QLabel(f"SERVER  {server_address}")
        self._lan_label = QLabel("LAN ENABLED" if lan_allowed else "LOCALHOST ONLY")
        self._sessions_label = QLabel("SESSIONS  0")
        self._capture_label = QLabel("CAPTURE  OFF")
        for label in (self._server_label, self._lan_label, self._sessions_label, self._capture_label):
            label.setObjectName("statusLabel")
            status_row.addWidget(label)
        status_row.addStretch(1)
        layout.addLayout(status_row)

        tabs = QTabWidget()
        self._dashboard = Dashboard()
        tabs.addTab(self._dashboard, "Dashboard")
        self._session_list = QListWidget()
        tabs.addTab(self._session_list, "Sessions")
        layout.addWidget(tabs, 1)

        emergency_button = QPushButton("EMERGENCY DISCONNECT")
        emergency_button.setObjectName("emergencyButton")
        emergency_button.clicked.connect(self._handle_emergency)
        layout.addWidget(emergency_button)

        self.setCentralWidget(central)

        self._metrics_timer = QTimer(self)
        self._metrics_timer.setInterval(self.REFRESH_INTERVAL_MS)
        self._metrics_timer.timeout.connect(self._refresh_metrics)
        self._metrics_timer.start()

    def set_sessions(self, sessions: list[str]) -> None:
        """Replace the displayed active-session entries."""
        self._session_list.clear()
        self._session_list.addItems(sessions)
        self._sessions_label.setText(f"SESSIONS  {len(sessions)}")

    def post_sessions(self, sessions: list[str]) -> None:
        """Thread-safe session update: safe to call from any thread."""
        self.sessionsChanged.emit(list(sessions))

    def post_capture_state(self, active: bool) -> None:
        """Thread-safe capture-indicator update: safe from any thread."""
        self.captureChanged.emit(bool(active))

    def _set_capture_state(self, active: bool) -> None:
        """Reflect the consent-gated capture state (GUI thread only)."""
        self._capture_label.setText("CAPTURE  ON" if active else "CAPTURE  OFF")

    def _refresh_metrics(self) -> None:
        """Poll the metrics provider and refresh the dashboard cards."""
        if self._metrics_provider is None:
            return
        try:
            metrics = self._metrics_provider()
        except Exception:
            return  # a bad metrics sample must never break the GUI loop
        self._dashboard.update_metrics(metrics)

    def _handle_emergency(self) -> None:
        """Run the emergency callback and clear the session view."""
        if self._emergency_callback is not None:
            self._emergency_callback()
        self.set_sessions([])

    def closeEvent(self, event: QCloseEvent) -> None:
        """Stop the refresh timer and run the shutdown hook once."""
        self._metrics_timer.stop()
        if self._on_shutdown is not None:
            try:
                self._on_shutdown()
            except Exception:
                pass
        super().closeEvent(event)
