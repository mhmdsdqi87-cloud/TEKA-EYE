"""Explicit-consent desktop capture engine for the Windows host.

Security contract:

- Capture runs ONLY while an explicitly authorized session is active.
  The session token supplied to :meth:`start_stream` is validated by the
  session manager injected via :meth:`set_session_validator`.
- Every start and stop writes an audit record; an audit logger must be
  configured before capture can start, so hidden capture is impossible.
- The host GUI is notified through :meth:`set_host_indicator` so a
  visible "REMOTE SESSION ACTIVE" overlay is shown while streaming.
- Frame generation is pull-based (:meth:`grab_frame`) with fps-based
  throttling; nothing is transmitted by this module itself.

On non-Windows platforms the interface remains importable but
:meth:`start_stream` raises RuntimeError; there is no Linux capture
fallback because consented capture is a Windows-host capability.
"""
from __future__ import annotations

import io
import sys
import threading
import time
from typing import Callable, Optional

from security.authentication import hash_token

QUALITY_JPEG: dict[str, int] = {"low": 40, "medium": 70, "high": 90}


class DesktopCaptureEngine:
    """Session-gated screen capture producing compressed frames."""

    MAX_FPS = 30

    def __init__(self) -> None:
        self._active = False
        self._session_hash: Optional[str] = None
        self._session_token: Optional[str] = None
        self._quality = "medium"
        self._fps = 15
        self._sct = None
        self._lock = threading.Lock()
        self._validator: Optional[Callable[[str], bool]] = None
        self._audit = None
        self._indicator: Optional[Callable[[bool], None]] = None
        self._last_frame: Optional[bytes] = None
        self._last_grab = 0.0

    def set_session_validator(self, validator: Callable[[str], bool]) -> None:
        """Inject the session-manager callback that authorizes capture."""
        self._validator = validator

    def set_audit_logger(self, audit) -> None:
        """Inject the audit logger (security.audit_log.AuditLog)."""
        self._audit = audit

    def set_host_indicator(self, callback: Callable[[bool], None]) -> None:
        """Register the GUI overlay callback shown during active capture."""
        self._indicator = callback

    def _require_wiring(self) -> None:
        if self._validator is None:
            raise RuntimeError("A session validator must be configured before capture")
        if self._audit is None:
            raise RuntimeError("An audit logger must be configured before capture")

    def _notify_indicator(self, active: bool) -> None:
        if self._indicator is not None:
            try:
                self._indicator(active)
            except Exception:
                pass  # GUI failures must never break the capture state machine

    def start_stream(self, session_token: str, quality: str = "medium", fps: int = 15) -> None:
        """Start capture for an active authorized session.

        Raises RuntimeError on non-Windows platforms or when already
        active, ValueError for a bad quality level, and PermissionError
        when the session token is not an active authorized session.
        """
        self._require_wiring()
        if sys.platform != "win32":
            raise RuntimeError("Desktop capture requires the Windows host session")
        if quality not in QUALITY_JPEG:
            raise ValueError(f"Unsupported quality: {quality!r}")
        fps = max(1, min(int(fps), self.MAX_FPS))
        if not self._validator(session_token):
            raise PermissionError("Desktop capture requires an active authorized session")
        with self._lock:
            if self._active:
                raise RuntimeError("A capture stream is already active")
            import mss

            self._sct = mss.mss()
            self._active = True
            self._session_token = session_token
            self._session_hash = hash_token(session_token)
            self._quality = quality
            self._fps = fps
            self._last_frame = None
            self._last_grab = 0.0
        self._audit.log("CAPTURE", "Desktop capture started for an authorized session")
        self._notify_indicator(True)

    @property
    def is_active(self) -> bool:
        """Return True while a capture stream is running."""
        with self._lock:
            return self._active

    def grab_frame(self) -> bytes:
        """Return the next compressed frame (JPEG when Pillow is installed,
        otherwise PNG via mss's encoder). Throttled to the configured fps.

        Every grab re-validates the session token against the session
        manager: the moment a session is stopped, expired, or revoked,
        capture halts — a stopped session can never keep collecting
        frames.
        """
        with self._lock:
            if not self._active or self._sct is None:
                raise RuntimeError("Capture stream is not active")
            token = self._session_token
        if token is None or self._validator is None or not self._validator(token):
            self.stop_stream()
            raise PermissionError("Session is no longer authorized; capture stopped")
        with self._lock:
            now = time.monotonic()
            if self._last_frame is not None and now - self._last_grab < 1.0 / max(self._fps, 1):
                return self._last_frame
            monitors = self._sct.monitors
            shot = self._sct.grab(monitors[1] if len(monitors) > 1 else monitors[0])
            frame = self._encode(shot, self._quality)
            self._last_frame = frame
            self._last_grab = now
            return frame

    def _encode(self, shot, quality: str) -> bytes:
        """Encode an mss shot to JPEG (Pillow) or PNG (mss.tools)."""
        try:
            from PIL import Image
        except ImportError:
            import mss.tools

            return mss.tools.to_png(shot.rgb, shot.size)
        image = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=QUALITY_JPEG[quality])
        return buffer.getvalue()

    def stop_stream(self) -> bool:
        """Stop an active capture stream; returns True when one was running."""
        with self._lock:
            if not self._active:
                return False
            self._active = False
            self._session_token = None
            self._session_hash = None
            self._last_frame = None
            sct, self._sct = self._sct, None
        if sct is not None:
            try:
                sct.close()
            except Exception:
                pass
        if self._audit is not None:
            self._audit.log("CAPTURE", "Desktop capture stopped")
        self._notify_indicator(False)
        return True
