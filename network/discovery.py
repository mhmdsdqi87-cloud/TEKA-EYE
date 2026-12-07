"""LAN service discovery over UDP broadcast (port 47880).

Discovery responses reveal service presence only: the service name, the
local API port, and the hostname. They never carry tokens, credentials,
or session material. All subsequent traffic is protected by TLS and
device tokens; discovery is purely a "who is here" beacon.
"""
from __future__ import annotations

import json
import platform
import socket
import threading
import time
from typing import Optional

DISCOVERY_PORT = 47880
PROBE_MARKER = "TEKA_EYE_DISCOVER"
SERVICE_NAME = "TEKA_EYE"


class DiscoveryResponder:
    """Answers UDP discovery probes with a minimal service descriptor."""

    def __init__(self, api_port: int, service_name: str = SERVICE_NAME) -> None:
        """Store the API port that responses should advertise."""
        self._api_port = int(api_port)
        self._service_name = service_name
        self._stop = threading.Event()
        self._socket: Optional[socket.socket] = None

    def _build_response(self) -> bytes:
        payload = {
            "service": self._service_name,
            "port": self._api_port,
            "hostname": platform.node(),
        }
        return json.dumps(payload).encode("utf-8")

    def _handle_datagram(self, data: bytes, addr) -> None:
        try:
            probe = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if not isinstance(probe, dict) or probe.get("probe") != PROBE_MARKER:
            return
        if self._socket is None:
            return
        try:
            self._socket.sendto(self._build_response(), addr)
        except OSError:
            pass

    def serve_forever(self) -> None:
        """Bind the discovery port and answer probes until stopped.

        If the port is already bound (a second responder) this method
        exits quietly; only one responder should run per host.
        """
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("", DISCOVERY_PORT))
        except OSError:
            sock.close()
            return
        sock.settimeout(0.5)
        self._socket = sock
        while not self._stop.is_set():
            try:
                data, addr = sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break
            self._handle_datagram(data, addr)
        try:
            sock.close()
        finally:
            self._socket = None

    def start(self) -> threading.Thread:
        """Start the responder in a daemon thread and return it."""
        thread = threading.Thread(target=self.serve_forever, name="teka-eye-discovery", daemon=True)
        thread.start()
        return thread

    def stop(self) -> None:
        """Signal the responder loop to exit."""
        self._stop.set()


def discover_hosts(timeout: float = 1.5, probe_port: int = DISCOVERY_PORT) -> list[dict]:
    """Broadcast a discovery probe and collect responder descriptions.

    Returns one dict per responding address: {'address', 'service',
    'port', 'hostname'}. Duplicate responses from the same address are
    deduplicated.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(0.4)
    probe = json.dumps({"probe": PROBE_MARKER}).encode("utf-8")
    results: dict[str, dict] = {}
    deadline = time.monotonic() + max(timeout, 0.1)
    try:
        try:
            sock.sendto(probe, ("<broadcast>", probe_port))
        except OSError:
            return []
        while time.monotonic() < deadline:
            try:
                data, addr = sock.recvfrom(2048)
            except socket.timeout:
                continue
            try:
                payload = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(payload, dict) or payload.get("service") != SERVICE_NAME:
                continue
            results[addr[0]] = {
                "address": addr[0],
                "service": payload.get("service"),
                "port": payload.get("port"),
                "hostname": payload.get("hostname"),
            }
    finally:
        sock.close()
    return list(results.values())
