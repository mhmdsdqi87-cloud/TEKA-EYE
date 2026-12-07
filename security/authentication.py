"""Token and pairing-code utilities for TEKA EYE authentication.

Pairing codes use an unambiguous alphabet (no 0/O/1/I) so they can be
read aloud or transcribed reliably. Session tokens are 32-byte
urlsafe random values; only their SHA-256 hashes are ever stored, and
comparisons are constant time to prevent timing oracles.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time

UNAMBIGUOUS_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PAIRING_CODE_GROUP_LENGTH = 4
DEFAULT_PAIRING_TTL_SECONDS = 600


class PairingError(Exception):
    """Raised when a pairing code is invalid, expired, or already used."""


def generate_pairing_code() -> str:
    """Return a 'TEKA-XXXX-XXXX' code drawn from the unambiguous alphabet."""
    def group() -> str:
        return "".join(secrets.choice(UNAMBIGUOUS_ALPHABET) for _ in range(PAIRING_CODE_GROUP_LENGTH))

    return f"TEKA-{group()}-{group()}"


def generate_session_token() -> str:
    """Return a cryptographically random 32-byte urlsafe session token."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Return the SHA-256 hex digest of a token (never store raw tokens)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_compare(left: str, right: str) -> bool:
    """Compare two strings in constant time."""
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


class PairingCodeStore:
    """In-memory single-use pairing codes with expiry."""

    def __init__(self) -> None:
        self._codes: dict[str, float] = {}
        self._lock = threading.Lock()

    def _purge_expired_locked(self) -> None:
        now = time.monotonic()
        expired = [code for code, expiry in self._codes.items() if expiry <= now]
        for code in expired:
            del self._codes[code]

    def create_code(self, ttl: int = DEFAULT_PAIRING_TTL_SECONDS) -> str:
        """Issue a fresh single-use code valid for ttl seconds."""
        code = generate_pairing_code()
        with self._lock:
            self._purge_expired_locked()
            self._codes[code] = time.monotonic() + max(int(ttl), 1)
        return code

    def consume_code(self, code: str) -> None:
        """Validate and burn a pairing code.

        Returns None on success; raises PairingError when the code is
        unknown, expired, or already consumed.
        """
        with self._lock:
            self._purge_expired_locked()
            if code not in self._codes:
                raise PairingError("Pairing code is invalid or expired")
            del self._codes[code]
