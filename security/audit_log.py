"""Structured, tamper-evident JSON-lines audit logging for the TEKA EYE host.

Audit records are appended to ``<data_dir>/audit.log``, one JSON object
per line, with UTC ISO-8601 timestamps. Every record carries the actor,
the operation, the outcome, and an optional device id, and is chained to
the previous record: each entry stores ``prev_hash`` and ``entry_hash``
(SHA-256 over the canonical serialization of the entry). Any later
modification or deletion of a stored line breaks the chain and is
detected by :meth:`AuditLog.verify_chain`.

Reliability contract:

* messages are sanitized (credential-shaped substrings redacted, 500
  character cap) and never contain file contents, keystrokes, or raw
  tokens;
* the file is rotated when it exceeds ``MAX_LOG_BYTES`` (old segments
  kept as ``audit.log.1`` .. ``audit.log.N``; the chain restarts from
  the genesis hash in every new segment);
* queries read at most ``MAX_READ_BYTES`` from the tail of the file,
  so auditing a huge log cannot exhaust memory;
* a failed write is never silently discarded: it is announced on
  stderr as CRITICAL, counted in :attr:`dropped_count`, and surfaced
  by the ``/api/audit/verify`` endpoint.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import threading
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

CATEGORIES = [
    "HOST", "AUTH", "DEVICE", "SESSION", "CAPTURE",
    "INPUT", "FILE", "PROCESS", "SECURITY", "NETWORK",
]
SEVERITIES = ["INFO", "WARNING", "ERROR", "CRITICAL"]
NOTIFY_TO_STDERR = {"WARNING", "ERROR", "CRITICAL"}
MAX_MESSAGE_LENGTH = 500
MAX_LOG_BYTES = 5 * 1024 * 1024
MAX_ROTATED_FILES = 5
MAX_READ_BYTES = 512 * 1024
GENESIS_HASH = "0" * 64

_REDACTION_PATTERN = re.compile(
    r"\bbearer\s+[A-Za-z0-9._~+/-]{8,}"
    r"|\b(token|password|secret|api[_-]?key)\b\s*[=:]\s*\S+"
    r"|\bauthorization\b\s*[=:]\s*(?:bearer\s+)?\S+",
    re.IGNORECASE,
)


def _canonical_payload(entry: dict) -> str:
    """Canonical JSON serialization used for chain hashing."""
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _entry_hash(prev_hash: str, payload: str) -> str:
    digest = hashlib.sha256()
    digest.update(prev_hash.encode("utf-8"))
    digest.update(payload.encode("utf-8"))
    return digest.hexdigest()


class AuditLog:
    """Append-only, hash-chained structured audit log with query support."""

    def __init__(self, data_dir: str | Path) -> None:
        """Create the audit log file inside data_dir when possible."""
        self._path = Path(data_dir) / "audit.log"
        self._lock = threading.Lock()
        self._dropped = 0
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        self._repair_incomplete_tail()
        self._last_hash = self._read_last_hash_locked()

    def _repair_incomplete_tail(self) -> None:
        """Repair a crash-truncated final line at boot (never silent).

        A process crash or power loss mid-append can leave an
        unterminated partial line at the end of the file. Left in place,
        that partial line would poison chain verification forever: once
        new entries were appended after it, the broken line would no
        longer be the file tail and strict verification would fail on
        every later check. At startup the tail is therefore repaired:

        * a line that parses as a complete chain entry was written
          atomically and only lost its newline — it is committed by
          appending the terminator;
        * anything else (partial JSON, garbage) was never a committed
          record — it carries no valid hash — and is truncated away.

        Both outcomes are announced on stderr so the repair is never
        silent. Well-terminated tampered content is NEVER touched: only
        an unterminated final line qualifies, so injected/replaced
        records still break verification exactly as before.
        """
        try:
            if not self._path.exists():
                return
            size = self._path.stat().st_size
            if size == 0:
                return
            with open(self._path, "rb") as handle:
                handle.seek(size - 1)
                if handle.read(1) == b"\n":
                    return  # every line terminated; nothing to repair
            start = max(0, size - 4096)
            with open(self._path, "rb") as handle:
                handle.seek(start)
                chunk = handle.read()
            cut = chunk.rfind(b"\n")
            tail_offset = start + cut + 1 if cut >= 0 else 0
            tail = chunk[cut + 1 :] if cut >= 0 else chunk
            try:
                entry = json.loads(tail.decode("utf-8", errors="replace"))
                complete_record = isinstance(entry, dict) and isinstance(
                    entry.get("entry_hash"), str
                )
            except (json.JSONDecodeError, UnicodeDecodeError):
                complete_record = False
            if complete_record:
                # The record reached the disk intact and merely lost its
                # terminator in the crash window: commit it, do not erase.
                with open(self._path, "ab") as handle:
                    handle.write(b"\n")
                print(
                    "[AUDIT] INFO: recovered a complete but unterminated audit "
                    "record after a crash; newline terminator restored",
                    file=sys.stderr,
                )
            else:
                with open(self._path, "r+b") as handle:
                    handle.truncate(tail_offset)
                print(
                    "[AUDIT] WARNING: repaired an incomplete audit tail left by a "
                    f"crash ({size - tail_offset} byte(s) of unterminated data "
                    "discarded); the chain resumes at the last committed record",
                    file=sys.stderr,
                )
        except OSError:
            # An unreadable/unwritable file must not crash the host at
            # boot; whatever is wrong stays visible to verify_chain().
            pass

    # ------------------------------------------------------------ writing

    @staticmethod
    def sanitize(message: str) -> str:
        """Redact credential-shaped substrings and truncate to 500 chars."""
        redacted = _REDACTION_PATTERN.sub("<redacted>", message)
        return redacted[:MAX_MESSAGE_LENGTH]

    def log(
        self,
        category: str,
        message: str,
        severity: str = "INFO",
        device_id: str | None = None,
        actor: str | None = None,
        operation: str | None = None,
        result: str | None = None,
    ) -> None:
        """Append one sanitized, chain-linked audit record.

        ``actor`` identifies who performed the action (e.g. ``operator-
        console`` or a device id); ``operation`` names the action; and
        ``result`` records the outcome (``ok`` / ``denied`` / ``error``).
        WARNING+ records are additionally printed to stderr.
        """
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "category": str(category).upper(),
            "severity": str(severity).upper(),
            "device_id": device_id,
            "actor": actor,
            "operation": str(operation) if operation else None,
            "result": str(result) if result else None,
            "message": self.sanitize(str(message)),
        }
        with self._lock:
            payload["prev_hash"] = self._last_hash
            payload["entry_hash"] = _entry_hash(payload["prev_hash"], _canonical_payload(payload))
            line = json.dumps(payload, ensure_ascii=True)
            try:
                self._rotate_if_needed_locked()
                with open(self._path, "a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
                self._last_hash = payload["entry_hash"]
            except OSError:
                # Audit failures must never crash the host, but they are
                # never silent either: announce, count, surface via verify.
                self._dropped += 1
                print(
                    f"[AUDIT] CRITICAL: audit write failed ({self._dropped} dropped so far); "
                    "disk/state of the audit trail is degraded",
                    file=sys.stderr,
                )
        if payload["severity"] in NOTIFY_TO_STDERR:
            print(
                f"[AUDIT] {payload['severity']} {payload['category']}: {payload['message']}",
                file=sys.stderr,
            )

    def _rotate_if_needed_locked(self) -> None:
        """Shift audit.log -> audit.log.1 -> ... when the size cap is hit."""
        try:
            if not self._path.exists() or self._path.stat().st_size < MAX_LOG_BYTES:
                return
        except OSError:
            return
        oldest = Path(str(self._path) + f".{MAX_ROTATED_FILES}")
        if oldest.exists():
            try:
                oldest.unlink()
            except OSError:
                pass
        for index in range(MAX_ROTATED_FILES - 1, 0, -1):
            src = Path(str(self._path) + f".{index}")
            if src.exists():
                try:
                    src.replace(Path(str(self._path) + f".{index + 1}"))
                except OSError:
                    pass
        try:
            self._path.replace(Path(str(self._path) + ".1"))
        except OSError:
            pass

    # ------------------------------------------------------------ reading

    def _tail_lines(self) -> list[str]:
        """Return recent complete lines, reading at most MAX_READ_BYTES."""
        if not self._path.exists():
            return []
        try:
            size = self._path.stat().st_size
            with open(self._path, "rb") as handle:
                if size > MAX_READ_BYTES:
                    handle.seek(size - MAX_READ_BYTES)
                    handle.readline()  # drop the (possibly partial) first line
                raw = handle.read()
            return raw.decode("utf-8", errors="replace").splitlines()
        except OSError:
            return []

    def query(
        self,
        category: str | None = None,
        severity: str | None = None,
        limit: int = 200,
    ) -> list[dict]:
        """Return the most recent matching entries (newest first)."""
        wanted_category = category.upper() if category else None
        wanted_severity = severity.upper() if severity else None
        cap = max(1, min(int(limit), 1000))
        matches: list[dict] = []
        for line in reversed(self._tail_lines()):
            if len(matches) >= cap:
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

    def _read_last_hash_locked(self) -> str:
        """Recover the chain head from the tail of the current segment."""
        for line in reversed(self._tail_lines()):
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(entry.get("entry_hash"), str):
                return entry["entry_hash"]
        return GENESIS_HASH

    # ------------------------------------------------------- verification

    def verify_chain(self, limit: int = 1000) -> dict:
        """Recompute the hash chain over the most recent ``limit`` lines.

        Returns a summary dict: ``valid`` (bool), ``checked`` (entries
        verified), ``dropped_writes`` (lifetime failed writes), and
        ``first_broken_at`` (timestamp of the first broken link, when
        found). Rotated segments are verified independently: a chain
        restart at a segment boundary is expected and not a failure.

        STRICT tamper semantics: every line inside the verification
        window must be a well-formed chain entry. A line that fails to
        parse or carries no ``entry_hash`` breaks verification — an
        attacker must not be able to inject, replace, or append content
        without failing verification. The single tolerated condition is
        a JSON-INCOMPLETE final line (a crash mid-append), reported
        honestly via ``incomplete_tail`` instead of being hidden.
        """
        lines = self._tail_lines()[-max(1, min(int(limit), 5000)):]
        entries: list[dict] = []
        valid = True
        first_broken_at: str | None = None
        incomplete_tail = 0
        expected_prev = GENESIS_HASH
        for index, line in enumerate(lines):
            is_last_line = index == len(lines) - 1
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                if is_last_line and not line.strip().endswith("}"):
                    # Truncated mid-append (crash while writing): tolerated,
                    # but surfaced honestly so it is never silently hidden.
                    incomplete_tail += 1
                    continue
                valid = False
                first_broken_at = None  # no entry to attribute it to
                break
            if not isinstance(entry, dict) or not isinstance(entry.get("entry_hash"), str):
                # Well-formed JSON that is not a chain entry: injected or
                # replaced content. This is tampering, not noise.
                valid = False
                first_broken_at = str(entry.get("timestamp")) if isinstance(entry, dict) else None
                break
            claimed_prev = entry.get("prev_hash")
            claimed_hash = entry.get("entry_hash")
            payload = {k: v for k, v in entry.items() if k != "entry_hash"}
            recomputed = _entry_hash(str(claimed_prev), _canonical_payload(payload))
            if claimed_prev != expected_prev or recomputed != claimed_hash:
                valid = False
                first_broken_at = str(entry.get("timestamp"))
                break
            expected_prev = str(claimed_hash)
            entries.append(entry)
        with self._lock:
            dropped = self._dropped
        return {
            "valid": valid and dropped == 0,
            "checked": len(entries),
            "dropped_writes": dropped,
            "incomplete_tail": incomplete_tail,
            "first_broken_at": first_broken_at,
        }

    @property
    def dropped_count(self) -> int:
        """Number of audit writes that failed since process start."""
        with self._lock:
            return self._dropped
