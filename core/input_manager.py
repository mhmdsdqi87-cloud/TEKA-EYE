"""Consent-gated remote input injection for the Windows host session.

Security contract (non-negotiable):

- This module NEVER records, stores, or transmits keystroke contents.
  Audit entries only note that an input event was dispatched; the key
  value, typed text, and clipboard contents are never logged.
- No keyboard or mouse hooks are installed at any time. Injection uses
  the documented Win32 ``SendInput`` API exclusively, and only when the
  process runs on Windows AND an explicitly authorized control session
  is active. Every dispatch call re-checks the session state.
- ``emergency_stop()`` immediately clears all control state.

On non-Windows platforms the manager keeps its session bookkeeping but
``dispatch_mouse`` / ``dispatch_key`` raise RuntimeError.
"""
from __future__ import annotations

import ctypes
import sys
import threading
from typing import Callable, Optional

from security.authentication import hash_token

_IS_WINDOWS = sys.platform == "win32"

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_ABSOLUTE = 0x8000

KEYEVENTF_KEYUP = 0x0002

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

VK_MAP: dict[str, int] = {
    "ENTER": 0x0D, "RETURN": 0x0D, "ESC": 0x1B, "SPACE": 0x20, "BACKSPACE": 0x08,
    "TAB": 0x09, "DELETE": 0x2E, "INSERT": 0x2D, "HOME": 0x24, "END": 0x23,
    "PAGEUP": 0x21, "PAGEDOWN": 0x22, "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27,
    "DOWN": 0x28, "SHIFT": 0x10, "CTRL": 0x11, "CONTROL": 0x11, "ALT": 0x12,
    "WIN": 0x5B,
}
VK_MAP.update({f"F{i}": 0x6F + i for i in range(1, 13)})

_BUTTON_FLAGS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


class _MOUSEINPUT(ctypes.Structure):
    """Win32 MOUSEINPUT layout."""

    _fields_ = [
        ("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    """Win32 KEYBDINPUT layout."""

    _fields_ = [
        ("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    """Win32 HARDWAREINPUT layout."""

    _fields_ = [("uMsg", ctypes.c_ulong), ("wParamL", ctypes.c_ushort), ("wParamH", ctypes.c_ushort)]


class _INPUTUNION(ctypes.Union):
    """Union of Win32 input structures."""

    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    """Win32 INPUT record."""

    _fields_ = [("type", ctypes.c_ulong), ("union", _INPUTUNION)]


_user32 = ctypes.WinDLL("user32", use_last_error=True) if _IS_WINDOWS else None


def _virtual_screen_metrics() -> tuple[int, int, int, int]:
    return (
        int(_user32.GetSystemMetrics(SM_XVIRTUALSCREEN)),
        int(_user32.GetSystemMetrics(SM_YVIRTUALSCREEN)),
        int(_user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)),
        int(_user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)),
    )


def _send_input(record: _INPUT) -> bool:
    return int(_user32.SendInput(1, ctypes.byref(record), ctypes.sizeof(_INPUT))) == 1


class InputManager:
    """Consent-gated remote mouse and keyboard dispatcher."""

    def __init__(self) -> None:
        self._session_hash: Optional[str] = None
        self._session_token: Optional[str] = None
        self._validator: Optional[Callable[[str], bool]] = None
        self._audit = None
        self._indicator: Optional[Callable[[bool], None]] = None
        self._lock = threading.Lock()

    def set_session_validator(self, validator: Callable[[str], bool]) -> None:
        """Inject the session-manager callback authorizing control."""
        self._validator = validator

    def set_audit_logger(self, audit) -> None:
        """Inject the audit logger (security.audit_log.AuditLog)."""
        self._audit = audit

    def set_indicator(self, callback: Callable[[bool], None]) -> None:
        """Register the GUI overlay callback shown during remote control."""
        self._indicator = callback

    def _log(self, category: str, message: str, severity: str = "INFO") -> None:
        if self._audit is not None:
            self._audit.log(category, message, severity)

    def _notify_indicator(self, active: bool) -> None:
        if self._indicator is not None:
            try:
                self._indicator(active)
            except Exception:
                pass

    def begin_control(self, session_token: str) -> None:
        """Activate remote input control for an authorized session."""
        if not session_token:
            raise PermissionError("A session token is required to begin remote control")
        if self._validator is None or not self._validator(session_token):
            raise PermissionError("Remote input control requires an active authorized session")
        with self._lock:
            self._session_token = session_token
            self._session_hash = hash_token(session_token)
        self._log("INPUT", "Remote input control started for an authorized session")
        self._notify_indicator(True)

    def end_control(self) -> None:
        """Deactivate remote input control."""
        with self._lock:
            was_active = self._session_hash is not None
            self._session_token = None
            self._session_hash = None
        if was_active:
            self._log("INPUT", "Remote input control ended")
            self._notify_indicator(False)

    def emergency_stop(self) -> None:
        """Kill-switch: clear all control state immediately."""
        with self._lock:
            self._session_token = None
            self._session_hash = None
        self._log("INPUT", "Emergency stop: remote input control state cleared", "CRITICAL")
        self._notify_indicator(False)

    def _ensure_ready(self) -> None:
        if not _IS_WINDOWS:
            raise RuntimeError("Remote input injection requires the Windows host session")
        with self._lock:
            token = self._session_token
        if token is None:
            raise RuntimeError("Remote input control session is not active")
        # Every dispatch re-checks session authorization against the
        # session manager: a stopped, expired, or revoked session loses
        # control immediately — injection can never outlive its consent.
        if self._validator is None or not self._validator(token):
            self.end_control()
            raise RuntimeError("Remote input control session is no longer authorized")

    def dispatch_mouse(self, event: dict) -> bool:
        """Dispatch one remote mouse event. Requires Windows + active session.

        Supported shapes: {'kind': 'move', 'x': int, 'y': int} for absolute
        moves, {'kind': 'move', 'dx': int, 'dy': int} for relative moves,
        {'kind': 'click', 'button': 'left'|'right'|'middle',
        'action': 'click'|'down'|'up'}, and {'kind': 'wheel', 'delta': int}.
        """
        self._ensure_ready()
        kind = str(event.get("kind", "move")).lower()
        if kind == "move":
            dispatched = self._mouse_move(event)
        elif kind == "click":
            dispatched = self._mouse_click(event)
        elif kind == "wheel":
            dispatched = self._mouse_wheel(event)
        else:
            raise ValueError(f"Unsupported mouse event kind: {kind!r}")
        if dispatched and kind != "move":
            self._log("INPUT", "mouse event dispatched")
        return dispatched

    def _mouse_move(self, event: dict) -> bool:
        if "x" in event and "y" in event:
            flags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE
            left, top, width, height = _virtual_screen_metrics()
            dx = round((int(event["x"]) - left) * 65535 / max(width - 1, 1))
            dy = round((int(event["y"]) - top) * 65535 / max(height - 1, 1))
        else:
            flags = MOUSEEVENTF_MOVE
            dx, dy = int(event.get("dx", 0)), int(event.get("dy", 0))
        record = _INPUT(type=INPUT_MOUSE)
        record.union.mi = _MOUSEINPUT(dx=dx, dy=dy, mouseData=0, dwFlags=flags, time=0, dwExtraInfo=0)
        return _send_input(record)

    def _mouse_click(self, event: dict) -> bool:
        button = str(event.get("button", "left")).lower()
        if button not in _BUTTON_FLAGS:
            raise ValueError(f"Unsupported mouse button: {button!r}")
        down_flag, up_flag = _BUTTON_FLAGS[button]
        action = str(event.get("action", "click")).lower()
        if action == "down":
            flags = down_flag
        elif action == "up":
            flags = up_flag
        elif action == "click":
            flags = down_flag | up_flag
        else:
            raise ValueError(f"Unsupported click action: {action!r}")
        record = _INPUT(type=INPUT_MOUSE)
        record.union.mi = _MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=flags, time=0, dwExtraInfo=0)
        return _send_input(record)

    def _mouse_wheel(self, event: dict) -> bool:
        delta = int(event.get("delta", 0)) & 0xFFFFFFFF
        record = _INPUT(type=INPUT_MOUSE)
        record.union.mi = _MOUSEINPUT(dx=0, dy=0, mouseData=delta, dwFlags=MOUSEEVENTF_WHEEL, time=0, dwExtraInfo=0)
        return _send_input(record)

    @staticmethod
    def _resolve_virtual_key(event: dict) -> Optional[int]:
        explicit = event.get("vk")
        if isinstance(explicit, int):
            return explicit
        key = event.get("key")
        if not key:
            return None
        token = str(key).strip().upper()
        if len(token) == 1 and (token.isdigit() or "A" <= token <= "Z"):
            return ord(token)
        return VK_MAP.get(token)

    def _send_key(self, vk: int, key_up: bool) -> bool:
        record = _INPUT(type=INPUT_KEYBOARD)
        record.union.ki = _KEYBDINPUT(
            wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP if key_up else 0, time=0, dwExtraInfo=0
        )
        return _send_input(record)

    def dispatch_key(self, event: dict) -> bool:
        """Dispatch one remote key event. Requires Windows + active session.

        Events specify {'action': 'down'|'up'|'tap'} and either
        {'vk': <virtual-key code>} or {'key': '<name|single char>'}.
        The key value is intentionally NOT logged anywhere.
        """
        self._ensure_ready()
        vk = self._resolve_virtual_key(event)
        if vk is None:
            raise ValueError("Unsupported key specification")
        action = str(event.get("action", event.get("kind", "tap"))).lower()
        if action == "down":
            dispatched = self._send_key(vk, key_up=False)
        elif action == "up":
            dispatched = self._send_key(vk, key_up=True)
        elif action == "tap":
            dispatched = self._send_key(vk, key_up=False) and self._send_key(vk, key_up=True)
        else:
            raise ValueError(f"Unsupported key action: {action!r}")
        self._log("INPUT", "key event dispatched")
        return dispatched
