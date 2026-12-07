"""Device pairing registry with JSON persistence.

Devices claim a pairing code, land in PENDING state, and gain access
only after the host operator approves them. Access tokens are issued
once at claim time; only their SHA-256 hashes are persisted. Revoked
devices fail authentication immediately.
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Tuple

from security.authentication import (
    PairingCodeStore,
    constant_time_compare,
    generate_session_token,
    hash_token,
)
from security.permissions import PermissionProfile


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class DeviceRecord:
    """A paired (or pending) control device."""

    STATUS_PENDING = "PENDING"
    STATUS_APPROVED = "APPROVED"
    STATUS_REVOKED = "REVOKED"

    device_id: str
    name: str
    device_type: str
    status: str = STATUS_PENDING
    profile: str = "VIEWER"
    token_hash: str = ""
    last_seen: str = ""

    def to_dict(self) -> dict:
        """Serialize the record (including token hash) for persistence."""
        return {
            "device_id": self.device_id,
            "name": self.name,
            "device_type": self.device_type,
            "status": self.status,
            "profile": self.profile,
            "token_hash": self.token_hash,
            "last_seen": self.last_seen,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DeviceRecord":
        """Rebuild a record from persisted JSON."""
        return cls(
            device_id=str(data.get("device_id", "")),
            name=str(data.get("name", "")),
            device_type=str(data.get("device_type", "")),
            status=str(data.get("status", cls.STATUS_PENDING)),
            profile=str(data.get("profile", "VIEWER")),
            token_hash=str(data.get("token_hash", "")),
            last_seen=str(data.get("last_seen", "")),
        )


class DeviceRegistry:
    """In-memory device registry persisted to <data_dir>/devices.json."""

    def __init__(self, data_dir: str | Path, pairing_store: PairingCodeStore) -> None:
        """Load persisted devices (tolerating missing or corrupt files)."""
        self._path = Path(data_dir) / "devices.json"
        self._pairing = pairing_store
        self._devices: dict[str, DeviceRecord] = {}
        self._lock = threading.Lock()
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            records = [DeviceRecord.from_dict(item) for item in raw]
        except (OSError, ValueError, TypeError, AttributeError):
            return
        with self._lock:
            self._devices = {record.device_id: record for record in records}

    def _save_locked(self) -> None:
        payload = [record.to_dict() for record in self._devices.values()]
        tmp_path = self._path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp_path, self._path)

    def pair_request(self, name: str, device_type: str, pairing_code: str) -> Tuple[DeviceRecord, str]:
        """Consume a pairing code and create a PENDING device.

        Returns the record plus the one-time access token (the raw token
        is returned exactly once and never stored in clear form).
        Raises PairingError when the code is invalid or expired.
        """
        self._pairing.consume_code(pairing_code)
        device_id = f"dev-{uuid.uuid4().hex[:12]}"
        token = generate_session_token()
        record = DeviceRecord(
            device_id=device_id,
            name=name[:80],
            device_type=device_type[:40],
            status=DeviceRecord.STATUS_PENDING,
            profile="VIEWER",
            token_hash=hash_token(token),
            last_seen=_utcnow(),
        )
        with self._lock:
            self._devices[device_id] = record
            self._save_locked()
        return record, token

    def approve(self, device_id: str, profile: str = "OPERATOR") -> DeviceRecord:
        """Approve a pending device with a permission profile.

        State machine guard: only PENDING devices can be approved and
        approved devices may have their profile re-assigned. REVOKED
        devices can never be resurrected through approval — they must
        re-pair with a fresh code and be approved again. Raises KeyError
        for unknown devices and ValueError for revoked devices or
        invalid profile names.
        """
        resolved = PermissionProfile.from_value(profile)  # ValueError on unknown
        with self._lock:
            record = self._devices.get(device_id)
            if record is None:
                raise KeyError(f"Unknown device: {device_id}")
            if record.status == DeviceRecord.STATUS_REVOKED:
                raise ValueError("Revoked devices cannot be approved again; a new pairing is required")
            record.status = DeviceRecord.STATUS_APPROVED
            record.profile = resolved.value
            self._save_locked()
        return record

    def revoke(self, device_id: str) -> DeviceRecord:
        """Revoke a device; its token stops working immediately.

        The stored token hash is destroyed so the credential cannot be
        resurrected by a status flip: re-approval issues a fresh token
        only through a new pairing claim.
        """
        with self._lock:
            record = self._devices.get(device_id)
            if record is None:
                raise KeyError(f"Unknown device: {device_id}")
            record.status = DeviceRecord.STATUS_REVOKED
            record.token_hash = ""
            self._save_locked()
        return record

    def authenticate(self, device_id: str, token: str) -> bool:
        """Constant-time credential check; only APPROVED devices pass."""
        with self._lock:
            record = self._devices.get(device_id)
            if record is None or record.status != DeviceRecord.STATUS_APPROVED:
                return False
            stored_hash = record.token_hash
        return constant_time_compare(stored_hash, hash_token(token))

    def touch_last_seen(self, device_id: str) -> None:
        """Update a device's last-seen timestamp and persist it."""
        with self._lock:
            record = self._devices.get(device_id)
            if record is None:
                return
            record.last_seen = _utcnow()
            self._save_locked()

    def get_device(self, device_id: str) -> DeviceRecord | None:
        """Return a device record or None when unknown."""
        with self._lock:
            return self._devices.get(device_id)

    def list_devices(self) -> list[DeviceRecord]:
        """Return a snapshot list of all device records."""
        with self._lock:
            return list(self._devices.values())

    def match_token(self, token: str) -> DeviceRecord | None:
        """Find an approved device by bearer token (constant-time compare)."""
        digest = hash_token(token)
        with self._lock:
            for record in self._devices.values():
                if record.status == DeviceRecord.STATUS_APPROVED and constant_time_compare(
                    record.token_hash, digest
                ):
                    return record
        return None
