"""Structured JSON-lines audit logging for the TEKA EYE host.

Audit records are appended to <data_dir>/audit.log, one JSON object per
line, with UTC ISO-8601 timestamps. Messages are sanitized before
storage: credential-shaped substrings (token=..., password=..., bearer
...) are redacted and messages are truncated to 500 characters. File
contents, keystrokes, and raw tokens are never written. WARNING and
above are additionally printed to stderr for operator visibility.
Log retention/rotation is an operator concern; the file is append-only.
"""
from __future__ import annotations

import json
import re
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

CATEGORIES = [
    "HOST", "AUTH", "DEVICE", "SESSION", "CAPTURE",
    "INPUT", "FILE", "PROCESS", "SECURITY", "NETWORK",
]
SEVERITIES = ["INFO", "WARNING", "ERROR", "CRITICAL"]
NOTIFY_TO_STDERR = {"WARNING", "ERROR", "CRITICAL"}
MAX_MESSAGE_LENGTH = 500

_REDACTION_PATTERN = re.compile(
    r"(?i)\b(token|password|secret|api[_-]?key|authorization|bearer)\b\s*[=:]\s*\S+"
)


class AuditLog:
    """Append-only structured audit log with query support."""

    def __init__(self, data_dir: str | Path) -> None:
        """Create the audit log file inside data_dir when possible."""
        self._path = Path(data_dir) / "audit.log"
        self._lock = threading.Lock()
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    @staticmethod
    def sanitize(message: str) -> str:
        """Redact credential-shaped substrings and truncate to 500 chars."""
        redacted = _REDACTION_PATTERN.sub("<redacted>", message)
        return redacted[:MAX_MESSAGE_LENGTH]

    def log(self, category: str, message: str, severity: str = "INFO", device_id: str | None = None) -> None:
        """Append one sanitized audit record; WARNING+ also hit stderr."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "category": str(category).upper(),
            "severity": str(severity).upper(),
            "device_id": device_id,
            "message": self.sanitize(str(message)),
        }
        line = json.dumps(entry, ensure_ascii=True)
        with self._lock:
            try:
                with open(self._path, "a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
            except OSError:
                pass  # audit failures must never crash the host
        if entry["severity"] in NOTIFY_TO_STDERR:
            print(f"[AUDIT] {entry['severity']} {entry['category']}: {entry['message']}", file=sys.stderr)

    def query(self, category: str | None = None, severity: str | None = None, limit: int = 200) -> list[dict]:
        """Return the most recent matching entries (newest first)."""
        if not self._path.exists():
            return []
        wanted_category = category.upper() if category else None
        wanted_severity = severity.upper() if severity else None
        try:
            with open(self._path, "r", encoding="utf-8") as handle:
                lines = handle.readlines()
        except OSError:
            return []
        matches: list[dict] = []
        for line in reversed(lines):
            if len(matches) >= max(int(limit), 1):
                break
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if wanted_category and entry.get("category") != wanted_category:
                continue
            if wanted_severity and entry.get("severity") != wanted_severity:
                continue
            matches.append(entry)
        return matches
