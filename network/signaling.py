"""Minimal local signaling registry for LAN-direct desktop streaming.

TEKA EYE streams the desktop over a direct connection between the host
and the paired device (WebRTC-style SDP handshake). This registry only
holds offer/answer metadata in memory on the host itself; entries expire
after 60 seconds. The media channel is LAN-direct: no external signaling
server, TURN relay, or internet route exists or will ever be used.
"""
from __future__ import annotations

import threading
import time
from typing import Optional, Union

PEER_TTL_SECONDS = 60


class PeerRegistry:
    """Expiring offer/answer mailbox keyed by device id."""

    def __init__(self, ttl_seconds: int = PEER_TTL_SECONDS) -> None:
        """Create an empty registry with the given entry lifetime."""
        self._ttl = int(ttl_seconds)
        self._peers: dict[str, dict] = {}
        self._lock = threading.Lock()

    def _purge_locked(self) -> None:
        now = time.monotonic()
        expired = [key for key, entry in self._peers.items() if now - entry["created"] > self._ttl]
        for key in expired:
            del self._peers[key]

    @staticmethod
    def _snapshot(device_id: str, entry: dict) -> dict:
        return {
            "device_id": device_id,
            "offer_sdp": entry["offer_sdp"],
            "answer_sdp": entry["answer_sdp"],
            "state": entry["state"],
            "age_seconds": round(time.monotonic() - entry["created"], 3),
        }

    def register_peer(self, device_id: str, offer_sdp: str) -> bool:
        """Store or refresh a device's SDP offer; resets its expiry clock."""
        with self._lock:
            self._purge_locked()
            self._peers[device_id] = {
                "offer_sdp": offer_sdp,
                "answer_sdp": None,
                "state": "OFFERED",
                "created": time.monotonic(),
            }
        return True

    def poll_peers(self, device_id: Optional[str] = None) -> Union[dict, list[dict], None]:
        """Return one peer snapshot when a device_id is given, else all peers."""
        with self._lock:
            self._purge_locked()
            if device_id is not None:
                entry = self._peers.get(device_id)
                return self._snapshot(device_id, entry) if entry else None
            return [self._snapshot(key, entry) for key, entry in self._peers.items()]

    def submit_answer(self, device_id: str, answer_sdp: str) -> bool:
        """Attach the host's SDP answer to a pending offer.

        Returns False when the peer is unknown, expired, or already
        answered (answers are final to prevent answer replay).
        """
        with self._lock:
            self._purge_locked()
            entry = self._peers.get(device_id)
            if entry is None or entry["answer_sdp"] is not None:
                return False
            entry["answer_sdp"] = answer_sdp
            entry["state"] = "ANSWERED"
        return True

    def drop_peer(self, device_id: str) -> bool:
        """Remove a peer entry; returns True when one existed."""
        with self._lock:
            return self._peers.pop(device_id, None) is not None

    def active_count(self) -> int:
        """Return the number of live (unexpired) peer entries."""
        with self._lock:
            self._purge_locked()
            return len(self._peers)
