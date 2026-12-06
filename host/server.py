"""TEKA EYE host API server (FastAPI).

Mirrors the Control Center REST contract. Security posture:

- Binds loopback by default; LAN exposure is an explicit settings flag.
- CORS is restricted to the local Control Center origins.
- A per-IP in-memory rate limiter (120 requests / 10 seconds) guards
  every route.
- Requests are local-or-authenticated: loopback callers (the owner's
  Control Center) pass freely; remote callers must present a valid
  device or session bearer token.
- OpenAPI/docs endpoints are disabled so the schema is never exposed.
- On startup a HOST ONLINE audit event is written; the emergency-stop
  endpoint terminates all sessions and resets consent-gated subsystems.

The consent-gated desktop capture and input engines are wired to the
session store and audit log here; the media channel itself is LAN-direct
(see network.signaling) and never leaves the local network.
"""
from __future__ import annotations

import platform
import threading
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone

import psutil
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from core.desktop_capture import DesktopCaptureEngine
from core.file_manager import FileManager, VaultAccessError
from core.input_manager import InputManager
from core.process_manager import kill_process, list_processes
from core.system_monitor import get_metrics
from host.configuration import get_settings
from security.audit_log import AuditLog
from security.authentication import (
    PairingCodeStore,
    PairingError,
    constant_time_compare,
    generate_session_token,
    hash_token,
)
from security.device_registry import DeviceRegistry
from security.permissions import PermissionProfile
from shared.models import (
    AuditEntry, DeviceInfo, EmergencyStopRequest, FileEntry, FileOpRequest,
    HostInfo, MetricsSnapshot, PairClaimRequest, PairCodeResponse,
    ProcessInfo, ProcessKillRequest, SessionStartRequest,
)

HOST_VERSION = "0.1.0"
RATE_WINDOW_SECONDS = 10.0
RATE_LIMIT_REQUESTS = 120
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}
LOCAL_ORIGINS = [
    "http://localhost:3000", "http://127.0.0.1:3000",
    "http://localhost:8787", "http://127.0.0.1:8787",
]

settings = get_settings()
settings.ensure_dirs()

AUDIT = AuditLog(settings.data_dir)
PAIRING = PairingCodeStore()
DEVICES = DeviceRegistry(settings.data_dir, PAIRING)
FILES = FileManager(settings.vault_roots)


class SessionStore:
    """In-memory authorized-session registry gating capture and input."""

    def __init__(self, ttl_seconds: int) -> None:
        self._ttl = int(ttl_seconds)
        self._sessions: dict[str, dict] = {}
        self._lock = threading.Lock()

    def _purge_locked(self) -> None:
        now = time.time()
        expired = [sid for sid, entry in self._sessions.items() if entry["expires_at"] <= now]
        for sid in expired:
            del self._sessions[sid]

    def start(self, device_id: str, profile: str) -> tuple[str, str, str]:
        """Create an active session; returns (session_id, token, expires_at)."""
        token = generate_session_token()
        session_id = uuid.uuid4().hex
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=self._ttl)
        with self._lock:
            self._sessions[session_id] = {
                "token_hash": hash_token(token),
                "device_id": device_id,
                "profile": profile,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "expires_at": expires_at.timestamp(),
                "active": True,
            }
        return session_id, token, expires_at.isoformat()

    def stop(self, session_id: str) -> bool:
        """Deactivate one session; returns False when unknown/stopped."""
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None or not entry["active"]:
                return False
            entry["active"] = False
        return True

    def stop_all(self) -> int:
        """Deactivate every session; returns how many were active."""
        with self._lock:
            count = sum(1 for entry in self._sessions.values() if entry["active"])
            for entry in self._sessions.values():
                entry["active"] = False
        return count

    def validate_token(self, token: str) -> bool:
        """Constant-time check of an active, unexpired session token."""
        digest = hash_token(token)
        now = time.time()
        with self._lock:
            self._purge_locked()
            for entry in self._sessions.values():
                if (
                    entry["active"]
                    and entry["expires_at"] > now
                    and constant_time_compare(entry["token_hash"], digest)
                ):
                    return True
        return False

    def active_sessions(self) -> list[dict]:
        """Return active sessions ordered by start time."""
        with self._lock:
            self._purge_locked()
            return [
                {
                    "session_id": sid,
                    "device_id": entry["device_id"],
                    "profile": entry["profile"],
                    "started_at": entry["started_at"],
                }
                for sid, entry in sorted(self._sessions.items(), key=lambda item: item[1]["started_at"])
                if entry["active"]
            ]


SESSIONS = SessionStore(settings.session_token_ttl)
CAPTURE = DesktopCaptureEngine()
INPUT = InputManager()
for engine in (CAPTURE, INPUT):
    engine.set_audit_logger(AUDIT)
    engine.set_session_validator(SESSIONS.validate_token)

_rate_buckets: dict[str, tuple[float, int]] = {}
_rate_lock = threading.Lock()


def rate_limit(request: Request) -> None:
    """Per-IP fixed-window rate limiter (120 requests / 10 seconds)."""
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _rate_lock:
        window_start, count = _rate_buckets.get(client_ip, (now, 0))
        if now - window_start >= RATE_WINDOW_SECONDS:
            window_start, count = now, 0
        count += 1
        _rate_buckets[client_ip] = (window_start, count)
    if count > RATE_LIMIT_REQUESTS:
        raise HTTPException(status_code=429, detail="Rate limit exceeded; slow down requests")


def guard_access(request: Request, authorization: str | None = Header(default=None)) -> None:
    """Local requests pass; remote requests need a valid bearer token."""
    client_ip = request.client.host if request.client else ""
    if authorization:
        token = (
            authorization.split(" ", 1)[1].strip()
            if authorization.lower().startswith("bearer ")
            else authorization.strip()
        )
        if SESSIONS.validate_token(token) or DEVICES.match_token(token) is not None:
            return
        AUDIT.log("AUTH", "Rejected request with invalid credentials", "WARNING")
        raise HTTPException(status_code=401, detail="Invalid or expired credentials")
    if client_ip in LOCAL_HOSTS:
        return
    AUDIT.log("AUTH", "Rejected unauthenticated remote request", "WARNING")
    raise HTTPException(status_code=401, detail="Authentication required for remote access")


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    AUDIT.log("HOST", f"HOST ONLINE: TEKA EYE host API v{HOST_VERSION} on {settings.server_address}")
    yield


app = FastAPI(
    title="TEKA EYE Host API",
    version=HOST_VERSION,
    lifespan=_lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    dependencies=[Depends(rate_limit), Depends(guard_access)],
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=LOCAL_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@contextmanager
def _vault_errors():
    """Translate vault/filesystem failures into HTTP error responses."""
    try:
        yield
    except VaultAccessError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Path not found") from exc
    except OSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/host", response_model=HostInfo)
def get_host_info() -> HostInfo:
    """Return host identity and connection details."""
    return HostInfo(
        name=platform.node() or "TEKA EYE Host",
        platform=platform.system(),
        os_version=platform.release(),
        host_version=HOST_VERSION,
        address=settings.bind_address,
        port=settings.host_port,
        lan_allowed=settings.allow_lan,
        vault_roots=settings.vault_roots,
    )


@app.get("/api/system/metrics", response_model=MetricsSnapshot)
def read_metrics() -> dict:
    """Return a full system metrics snapshot."""
    return get_metrics()


@app.get("/api/system/processes", response_model=list[ProcessInfo])
def read_processes() -> list[dict]:
    """List running processes (CPU usage descending)."""
    return list_processes()


@app.post("/api/system/processes/kill")
def terminate_process(request: ProcessKillRequest) -> dict:
    """Terminate a process; protected system processes are refused."""
    try:
        kill_process(request.pid, allow_protected=request.allow_protected)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except psutil.NoSuchProcess as exc:
        raise HTTPException(status_code=404, detail=f"No process with pid {request.pid}") from exc
    except psutil.AccessDenied as exc:
        raise HTTPException(status_code=403, detail="Access denied terminating the process") from exc
    AUDIT.log("PROCESS", f"Terminate requested for pid {request.pid}", "WARNING")
    return {"status": "terminated", "pid": request.pid}


@app.get("/api/files/list", response_model=list[FileEntry])
def list_files(path: str = Query(default="")) -> list[dict]:
    """List a directory inside the approved vault roots."""
    with _vault_errors():
        return FILES.list_dir(path or ".")


@app.post("/api/files/ops")
def file_operation(operation: FileOpRequest) -> dict:
    """Execute one sandboxed file operation."""
    if operation.action in ("rename", "copy", "move") and not operation.destination:
        raise HTTPException(status_code=400, detail=f"{operation.action} requires a destination")
    with _vault_errors():
        if operation.action == "mkdir":
            FILES.mkdir(operation.path)
        elif operation.action == "rename":
            FILES.rename(operation.path, operation.destination)
        elif operation.action == "delete":
            FILES.delete(operation.path)
        elif operation.action == "copy":
            FILES.copy(operation.path, operation.destination)
        else:
            FILES.move(operation.path, operation.destination)
    AUDIT.log("FILE", f"{operation.action} performed on '{operation.path}'")
    return {"status": "ok", "action": operation.action, "path": operation.path}


@app.get("/api/devices", response_model=list[DeviceInfo])
def list_devices() -> list[dict]:
    """List known devices and their pairing state (no token material)."""
    public = []
    for record in DEVICES.list_devices():
        data = record.to_dict()
        data.pop("token_hash", None)
        public.append(data)
    return public


@app.post("/api/devices/pair/code", response_model=PairCodeResponse)
def issue_pairing_code() -> PairCodeResponse:
    """Issue a single-use pairing code (host operator action)."""
    code = PAIRING.create_code(settings.pairing_code_ttl)
    expires_at = (datetime.now(timezone.utc) + timedelta(seconds=settings.pairing_code_ttl)).isoformat()
    AUDIT.log("DEVICE", "Pairing code issued by host operator", "WARNING")
    return PairCodeResponse(code=code, expires_at=expires_at)


@app.post("/api/devices/pair/claim")
def claim_pairing(request: PairClaimRequest) -> dict:
    """Exchange a pairing code for a pending device identity and token."""
    try:
        record, token = DEVICES.pair_request(request.name, request.device_type, request.pairing_code)
    except PairingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    AUDIT.log("DEVICE", f"Device claimed pairing: {record.name}", "WARNING", device_id=record.device_id)
    return {
        "device_id": record.device_id,
        "status": record.status,
        "profile": record.profile,
        "access_token": token,
    }


@app.post("/api/devices/{device_id}/approve")
def approve_device(device_id: str, payload: dict | None = Body(default=None)) -> dict:
    """Approve a pending device with a permission profile."""
    profile_value = (payload or {}).get("profile", "OPERATOR")
    try:
        profile = PermissionProfile.from_value(str(profile_value))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        record = DEVICES.approve(device_id, profile.value)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown device") from exc
    AUDIT.log("DEVICE", f"Device approved with profile {profile.value}", "WARNING", device_id=device_id)
    data = record.to_dict()
    data.pop("token_hash", None)
    return data


@app.post("/api/devices/{device_id}/revoke")
def revoke_device(device_id: str) -> dict:
    """Revoke a device; its tokens stop working immediately."""
    try:
        record = DEVICES.revoke(device_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown device") from exc
    AUDIT.log("DEVICE", "Device revoked", "WARNING", device_id=device_id)
    data = record.to_dict()
    data.pop("token_hash", None)
    return data


@app.get("/api/audit", response_model=list[AuditEntry])
def read_audit(
    category: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict]:
    """Return recent audit entries, optionally filtered."""
    return AUDIT.query(category=category, severity=severity, limit=limit)


@app.post("/api/sessions/start")
def start_session(request: SessionStartRequest) -> dict:
    """Open an authorized session for an approved device."""
    if not DEVICES.authenticate(request.device_id, request.token):
        AUDIT.log("SESSION", "Session start refused: device authentication failed", "WARNING", device_id=request.device_id)
        raise HTTPException(status_code=401, detail="Device authentication failed")
    record = DEVICES.get_device(request.device_id)
    profile_value = request.profile or record.profile
    try:
        profile = PermissionProfile.from_value(profile_value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    session_id, token, expires_at = SESSIONS.start(request.device_id, profile.value)
    DEVICES.touch_last_seen(request.device_id)
    AUDIT.log("SESSION", f"Session started with profile {profile.value}", device_id=request.device_id)
    return {
        "session_id": session_id,
        "session_token": token,
        "profile": profile.value,
        "expires_at": expires_at,
    }


@app.post("/api/sessions/{session_id}/stop")
def stop_session(session_id: str) -> dict:
    """Stop an active session."""
    if not SESSIONS.stop(session_id):
        raise HTTPException(status_code=404, detail="Session not found or already stopped")
    AUDIT.log("SESSION", "Session stopped")
    return {"status": "stopped", "session_id": session_id}


def emergency_stop_all() -> int:
    """Terminate every session, capture stream, and input control state."""
    stopped = SESSIONS.stop_all()
    try:
        CAPTURE.stop_stream()
    except Exception:
        pass
    INPUT.emergency_stop()
    AUDIT.log("SECURITY", "Emergency stop: all sessions terminated, capture and input reset", "CRITICAL")
    return stopped


@app.post("/api/security/emergency-stop")
def emergency_stop(request: EmergencyStopRequest = Body(default=EmergencyStopRequest())) -> dict:
    """Kill-switch: end all sessions and reset consent-gated subsystems."""
    stopped = emergency_stop_all()
    return {"stopped_sessions": stopped, "capture_active": CAPTURE.is_active}
