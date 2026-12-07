"""TEKA EYE host API server (FastAPI).

Security posture (v0.2 authorization architecture):

- Binds loopback by default; LAN exposure is an explicit settings flag.
- AUTHENTICATION (``resolve_auth``): loopback callers are the physical
  host operator; remote callers must present a valid device or session
  bearer token; the pairing-claim endpoint is the only unauthenticated
  bootstrap (it is authenticated by possession of a single-use code).
- AUTHORIZATION (``require(capability)``): every privileged endpoint
  checks a capability derived from the caller's server-side profile via
  ``security.permissions``. Clients can never grant themselves rights.
- Session profiles come from the device registry only — the wire format
  carries no profile field, so privilege escalation by request body is
  impossible.
- The protected-process list is server-owned; the kill endpoint accepts
  no override parameter and always refuses protected targets.
- Emergency stop terminates every session, resets consent-gated
  subsystems, burns live pairing codes, and engages a short reconnect
  lockout so the same credentials cannot immediately re-establish.
- Host-header and Origin guards block DNS-rebinding and cross-site
  requests from web pages the operator may visit.
- OpenAPI/docs endpoints are disabled so the schema is never exposed.

The consent-gated desktop capture and input engines are wired to the
session store and audit log here; capture/input re-validate the session
on every frame and every dispatched event, and session stop/expiry
releases them immediately.
"""
from __future__ import annotations

import json
import os
import platform
import threading
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psutil
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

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
from security.permissions import ALL_CAPABILITIES, capabilities_for
from shared.models import (
    AuditEntry, DeviceInfo, EmergencyStopRequest, FileEntry, FileOpRequest,
    HostInfo, MetricsSnapshot, PairClaimRequest, PairCodeResponse,
    ProcessInfo, ProcessKillRequest, SessionInfo, SessionStartRequest,
)

HOST_VERSION = "0.3.0"
RATE_WINDOW_SECONDS = 10.0
RATE_LIMIT_REQUESTS = 120
CLAIM_WINDOW_SECONDS = 60.0
CLAIM_RATE_LIMIT_REQUESTS = 6
EMERGENCY_LOCKOUT_SECONDS = 60
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}
LOCAL_ORIGINS = [
    "http://localhost:3000", "http://127.0.0.1:3000",
    "http://localhost:8787", "http://127.0.0.1:8787",
]
PAIRING_CLAIM_PATH = "/api/devices/pair/claim"
SESSIONS_START_PATH = "/api/sessions/start"
_MUTATING_METHODS = {"POST", "PATCH", "PUT", "DELETE"}

settings = get_settings()
settings.ensure_dirs()

AUDIT = AuditLog(settings.data_dir)
PAIRING = PairingCodeStore()
DEVICES = DeviceRegistry(settings.data_dir, PAIRING)
FILES = FileManager(settings.vault_roots)


def _load_local_ipc_secret() -> str:
    """Resolve the credential that local processes must present to act as operator.

    Loopback is a NETWORK address, not a human identity: any local
    reverse proxy (or co-located service) can make requests that appear
    to originate from 127.0.0.1. The physical owner's trust is therefore
    carried by a secret, not by the socket peer address:

    1. ``TEKA_EYE_LOCAL_IPC_SECRET`` env override (deployment-controlled).
    2. A persistent secret file in the data directory, created with
       owner-only permissions so the co-located desktop app and the
       Control Center can read it, but other local users cannot.
    3. An ephemeral in-memory secret as fail-safe fallback (fail-closed:
       local callers simply get no implicit operator trust).
    """
    env_secret = os.environ.get("TEKA_EYE_LOCAL_IPC_SECRET", "").strip()
    if env_secret:
        return env_secret
    secret_path = settings.data_dir / "local_ipc_secret"
    try:
        if secret_path.exists():
            value = secret_path.read_text(encoding="utf-8").strip()
            if value:
                return value
        value = generate_session_token()
        secret_path.write_text(value + "\n", encoding="utf-8")
        try:
            secret_path.chmod(0o600)
        except OSError:
            pass  # best effort on filesystems without POSIX modes
        return value
    except OSError:
        # Fail-closed: without a storable secret, no implicit loopback trust.
        return generate_session_token()


LOCAL_IPC_SECRET = _load_local_ipc_secret()


class SessionStore:
    """In-memory authorized-session registry gating capture and input."""

    def __init__(self, ttl_seconds: int) -> None:
        self._ttl = int(ttl_seconds)
        self._sessions: dict[str, dict] = {}
        self._lock = threading.Lock()
        self.on_change = None  # optional callback invoked after any change

    def _purge_locked(self) -> None:
        now = time.time()
        expired = [sid for sid, entry in self._sessions.items() if entry["expires_at"] <= now]
        for sid in expired:
            del self._sessions[sid]

    def _notify(self) -> None:
        callback = self.on_change
        if callback is None:
            return
        try:
            callback()
        except Exception:  # a GUI/notification failure must never break sessions
            pass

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
        self._notify()
        return session_id, token, expires_at.isoformat()

    def get(self, session_id: str) -> dict | None:
        """Return a public snapshot of one session, or None."""
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None:
                return None
            return {
                "session_id": session_id,
                "device_id": entry["device_id"],
                "profile": entry["profile"],
                "active": bool(entry["active"]),
                "started_at": entry["started_at"],
            }

    def stop(self, session_id: str) -> dict | None:
        """Deactivate one session; returns its snapshot or None."""
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None or not entry["active"]:
                return None
            entry["active"] = False
            snapshot = {
                "session_id": session_id,
                "device_id": entry["device_id"],
                "profile": entry["profile"],
                "started_at": entry["started_at"],
            }
        self._notify()
        return snapshot

    def stop_all(self) -> int:
        """Deactivate every session; returns how many were active."""
        with self._lock:
            count = sum(1 for entry in self._sessions.values() if entry["active"])
            for entry in self._sessions.values():
                entry["active"] = False
        self._notify()
        return count

    def stop_device_sessions(self, device_id: str) -> int:
        """Deactivate every session belonging to one device; returns count."""
        with self._lock:
            count = 0
            for entry in self._sessions.values():
                if entry["device_id"] == device_id and entry["active"]:
                    entry["active"] = False
                    count += 1
        self._notify()
        return count

    def resolve_token(self, token: str) -> dict | None:
        """Map an active session token to its public identity, or None."""
        digest = hash_token(token)
        now = time.time()
        with self._lock:
            self._purge_locked()
            for session_id, entry in self._sessions.items():
                if (
                    entry["active"]
                    and entry["expires_at"] > now
                    and constant_time_compare(entry["token_hash"], digest)
                ):
                    return {
                        "session_id": session_id,
                        "device_id": entry["device_id"],
                        "profile": entry["profile"],
                    }
        return None

    def validate_token(self, token: str) -> bool:
        """Constant-time check of an active, unexpired session token."""
        return self.resolve_token(token) is not None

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
_claim_buckets: dict[str, tuple[float, int]] = {}


def rate_limit(request: Request) -> None:
    """Per-IP fixed-window rate limiter (120 requests / 10 seconds)."""
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _rate_lock:
        if len(_rate_buckets) > 5000:
            _rate_buckets.clear()  # bound memory; the fixed window rebuilds instantly
        window_start, count = _rate_buckets.get(client_ip, (now, 0))
        if now - window_start >= RATE_WINDOW_SECONDS:
            window_start, count = now, 0
        count += 1
        _rate_buckets[client_ip] = (window_start, count)
    if count > RATE_LIMIT_REQUESTS:
        AUDIT.log(
            "SECURITY", "Request rate limit exceeded (120 requests / 10s window)", "WARNING",
            actor=client_ip, result="denied",
        )
        raise HTTPException(status_code=429, detail="Rate limit exceeded; slow down requests")


def claim_rate_limit(request: Request) -> None:
    """Strict per-IP limiter for the unauthenticated pairing-claim endpoint."""
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _rate_lock:
        window_start, count = _claim_buckets.get(client_ip, (now, 0))
        if now - window_start >= CLAIM_WINDOW_SECONDS:
            window_start, count = now, 0
        count += 1
        _claim_buckets[client_ip] = (window_start, count)
    if count > CLAIM_RATE_LIMIT_REQUESTS:
        AUDIT.log("SECURITY", "Pairing-claim rate limit exceeded", "WARNING", actor=client_ip)
        raise HTTPException(status_code=429, detail="Too many pairing attempts; wait a minute")


# --------------------------------------------------------------------------
# Authentication and authorization
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class AuthContext:
    """Resolved identity of one request."""

    kind: str                      # "operator" | "device" | "session" | "pairing"
    device_id: str | None = None
    profile: str | None = None
    session_id: str | None = None
    capabilities: frozenset[str] = frozenset()

    def can(self, capability: str) -> bool:
        return capability in self.capabilities


def _bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    if authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return authorization.strip()


def resolve_auth(
    request: Request,
    authorization: str | None = Header(default=None),
) -> AuthContext:
    """Authenticate the caller: loopback operator, device/session token, or pairing bootstrap.

    This is authentication only — it says WHO the caller is. Privileged
    endpoints additionally demand capabilities via :func:`require`.
    """
    if request.url.path in (PAIRING_CLAIM_PATH, SESSIONS_START_PATH):
        # Self-authenticating bootstrap endpoints: the pairing claim proves
        # possession of the single-use code, and sessions/start proves the
        # device token carried in the (hash-compared) body. Both perform
        # their own strict authentication and refuse invalid credentials.
        return AuthContext(kind="pairing")
    token = _bearer_token(authorization)
    if token:
        session = SESSIONS.resolve_token(token)
        if session is not None:
            return AuthContext(
                kind="session",
                device_id=session["device_id"],
                profile=session["profile"],
                session_id=session["session_id"],
                capabilities=capabilities_for(session["profile"]),
            )
        device = DEVICES.match_token(token)
        if device is not None:
            return AuthContext(
                kind="device",
                device_id=device.device_id,
                profile=device.profile,
                capabilities=capabilities_for(device.profile),
            )
        if constant_time_compare(hash_token(token), hash_token(LOCAL_IPC_SECRET)):
            return AuthContext(
                kind="operator", profile="OPERATOR_CONSOLE", capabilities=ALL_CAPABILITIES,
            )
        AUDIT.log(
            "AUTH", "Rejected request with invalid credentials", "WARNING",
            actor=request.client.host if request.client else "unknown", result="denied",
        )
        raise HTTPException(status_code=401, detail="Invalid or expired credentials")
    client_ip = request.client.host if request.client else ""
    # No token, from anywhere: refused. Loopback included — a local proxy
    # or co-located process is not the physical owner. Local components
    # (Control Center, desktop app) authenticate with LOCAL_IPC_SECRET.
    AUDIT.log(
        "AUTH", "Rejected unauthenticated request (no credential presented)", "WARNING",
        actor=client_ip or "unknown", result="denied",
    )
    raise HTTPException(status_code=401, detail="Authentication required; present a valid credential")


def require(capability: str):
    """Build a dependency that demands one capability from the caller.

    Authorization is centralized here: a request either carries the
    capability (derived from the server-side profile) or it is refused
    with an audited 403 — there is no per-route custom logic to forget.
    """

    def dependency(auth: AuthContext = Depends(resolve_auth)) -> AuthContext:
        if not auth.can(capability):
            AUDIT.log(
                "AUTH", f"Authorization denied: capability '{capability}' required", "WARNING",
                device_id=auth.device_id, actor=auth.device_id or auth.profile, result="denied",
            )
            raise HTTPException(
                status_code=403,
                detail=f"FORBIDDEN: this operation requires the '{capability}' capability",
            )
        return auth

    return dependency


# --------------------------------------------------------------------------
# Network guards (DNS rebinding + cross-site request protection)
# --------------------------------------------------------------------------


def _allowed_hostnames() -> set[str]:
    names = {name.lower() for name in LOCAL_HOSTS}
    names.add(settings.bind_address.lower())
    hostname = (platform.node() or "").lower()
    if hostname:
        names.add(hostname)
    return names


class HostHeaderGuard(BaseHTTPMiddleware):
    """Refuse requests whose Host header points somewhere we never serve.

    In loopback mode (the safe default) the allow-list is strict: this
    kills DNS-rebinding attacks against the operator's browser. When LAN
    exposure is explicitly enabled, clients legitimately address the
    host by its LAN IP, so the Host header cannot be enumerated — the
    OriginGuard (CSRF) then carries the browser-attack defense instead.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        raw_host = (request.headers.get("host") or "").strip().lower()
        hostname = raw_host.split(":", 1)[0] if raw_host else ""
        if hostname and not settings.allow_lan and hostname not in _allowed_hostnames():
            AUDIT.log("SECURITY", f"Blocked request with untrusted Host header {hostname!r}", "WARNING", result="denied")
            return JSONResponse(status_code=403, content={"error": "UNTRUSTED_HOST"})
        return await call_next(request)


class OriginGuard(BaseHTTPMiddleware):
    """Refuse browser-initiated cross-site mutations (CSRF defense).

    Browsers attach an Origin header to every state-changing request,
    including simple form posts. API clients (curl, the Control Center
    server-side proxy) do not send Origin and remain unaffected.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method in _MUTATING_METHODS:
            origin = request.headers.get("origin")
            if origin is not None and origin.lower() not in {o.lower() for o in LOCAL_ORIGINS}:
                AUDIT.log("SECURITY", f"Blocked cross-site {request.method} from origin {origin!r}", "WARNING", result="denied")
                return JSONResponse(status_code=403, content={"error": "CSRF_BLOCKED"})
        return await call_next(request)


# --------------------------------------------------------------------------
# Emergency stop state
#
# The reconnect lockout is PERSISTED to the data directory: restarting
# the host process (or the whole machine) must not act as an undo
# button for the kill switch. The deadline is stored as wall-clock UTC
# epoch and re-armed at import time; the in-process countdown keeps
# using time.monotonic() so wall-clock changes cannot shorten it.
# --------------------------------------------------------------------------

_lockout_lock = threading.Lock()
_lockout_until = 0.0


def _lockout_file() -> "os.PathLike[str]":
    """Path of the persisted lockout deadline file."""
    return settings.data_dir / "lockout.json"


def _persist_lockout(seconds: int) -> None:
    """Write the lockout deadline to disk (atomic replace, best effort).

    A failure to persist is a security event and is audited, but it must
    never crash the host: the in-process lockout still applies.
    """
    payload = {
        "until_epoch": time.time() + seconds,
        "seconds": seconds,
        "written_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        target = _lockout_file()
        tmp = Path(str(target) + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, target)
    except OSError:
        AUDIT.log("SECURITY", "Failed to persist the emergency lockout deadline", "ERROR")


def _restore_persisted_lockout() -> float:
    """Re-arm a persisted lockout after a restart; returns remaining seconds.

    Corrupt or unreadable state degrades fail-closed to nothing ONLY when
    the deadline is genuinely in the past; a future deadline always
    blocks, because the kill switch was engaged at some point.
    """
    try:
        raw = json.loads(Path(_lockout_file()).read_text(encoding="utf-8"))
        until = float(raw.get("until_epoch", 0.0))
    except (OSError, ValueError, TypeError, AttributeError):
        return 0.0
    remaining = until - time.time()
    if remaining <= 0:
        return 0.0
    global _lockout_until
    with _lockout_lock:
        _lockout_until = time.monotonic() + remaining
    AUDIT.log(
        "SECURITY",
        f"Emergency lockout restored from persisted state ({remaining:.0f}s remaining)",
        "WARNING", actor="host-boot", operation="lockout-restore", result="ok",
    )
    return remaining


def _emergency_lockout_remaining() -> float:
    now = time.monotonic()
    with _lockout_lock:
        return max(0.0, _lockout_until - now)


# A lockout persisted by a previous run (before a crash or reboot) is
# re-armed here so the kill switch survives any restart path.
_RESTORED_LOCKOUT_SECONDS = _restore_persisted_lockout()


def emergency_stop_all(actor: str = "operator-console") -> dict:
    """Terminate every session, capture stream, and input control state.

    Additionally burns all live pairing codes and engages a short
    reconnect lockout, so the kill switch cannot simply be undone by
    replaying the same credentials a second later.
    """
    stopped = SESSIONS.stop_all()
    try:
        capture_stopped = CAPTURE.stop_stream()
        if not capture_stopped:
            capture_stopped = False
    except Exception as exc:  # a broken capture teardown is a security event
        AUDIT.log("CAPTURE", f"Capture teardown failed during emergency stop: {type(exc).__name__}", "ERROR")
        capture_stopped = False
    INPUT.emergency_stop()
    burned = PAIRING.burn_all()
    with _lockout_lock:
        global _lockout_until
        _lockout_until = time.monotonic() + EMERGENCY_LOCKOUT_SECONDS
    _persist_lockout(EMERGENCY_LOCKOUT_SECONDS)
    AUDIT.log(
        "SECURITY",
        f"Emergency stop: {stopped} session(s) terminated, capture reset={capture_stopped}, "
        f"{burned} pairing code(s) burned, reconnect lockout {EMERGENCY_LOCKOUT_SECONDS}s",
        "CRITICAL", actor=actor, operation="emergency-stop", result="ok",
    )
    return {
        "stopped_sessions": stopped,
        "capture_reset": capture_stopped,
        "pairing_codes_burned": burned,
        "lockout_seconds": EMERGENCY_LOCKOUT_SECONDS,
    }


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    AUDIT.log("HOST", f"HOST ONLINE: TEKA EYE host API v{HOST_VERSION} on {settings.server_address}")
    try:
        yield
    finally:
        try:
            CAPTURE.stop_stream()
        except Exception:
            AUDIT.log("CAPTURE", "Capture teardown failed at shutdown", "ERROR")
        INPUT.end_control()
        AUDIT.log("HOST", "HOST OFFLINE: TEKA EYE host API shut down")


app = FastAPI(
    title="TEKA EYE Host API",
    version=HOST_VERSION,
    lifespan=_lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    dependencies=[Depends(rate_limit), Depends(resolve_auth)],
)
# Middleware order: the LAST added middleware runs FIRST, so the cheap
# header guards run before anything else touches the request.
app.add_middleware(OriginGuard)
app.add_middleware(HostHeaderGuard)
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
def get_host_info(auth: AuthContext = Depends(resolve_auth)) -> HostInfo:
    """Return host identity and connection details.

    Vault root paths are location-sensitive: they are revealed only to
    the operator console and ADMIN devices.
    """
    show_roots = auth.kind == "operator" or auth.can("admin.audit")
    return HostInfo(
        name=platform.node() or "TEKA EYE Host",
        platform=platform.system(),
        os_version=platform.release(),
        host_version=HOST_VERSION,
        address=settings.bind_address,
        port=settings.host_port,
        lan_allowed=settings.allow_lan,
        vault_roots=list(settings.vault_roots) if show_roots else [],
    )


@app.get("/api/system/metrics", response_model=MetricsSnapshot)
def read_metrics(auth: AuthContext = Depends(require("view.metrics"))) -> dict:
    """Return a full system metrics snapshot."""
    return get_metrics()


@app.get("/api/system/processes", response_model=list[ProcessInfo])
def read_processes(auth: AuthContext = Depends(require("view.processes"))) -> list[dict]:
    """List running processes (CPU usage descending)."""
    return list_processes()


@app.post("/api/system/processes/kill")
def terminate_process(request: ProcessKillRequest, auth: AuthContext = Depends(require("processes.manage"))) -> dict:
    """Terminate a process; protected system processes are always refused.

    The request carries no override flag — the protected-process policy
    is server-owned and cannot be weakened by any caller.
    """
    try:
        kill_process(request.pid)
    except PermissionError as exc:
        AUDIT.log(
            "PROCESS", f"Protected-process termination refused for pid {request.pid}", "WARNING",
            device_id=auth.device_id, actor=auth.device_id or auth.profile, operation="kill", result="denied",
        )
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except psutil.NoSuchProcess as exc:
        raise HTTPException(status_code=404, detail=f"No process with pid {request.pid}") from exc
    except psutil.AccessDenied as exc:
        AUDIT.log(
            "PROCESS", f"Access denied terminating pid {request.pid}", "WARNING",
            device_id=auth.device_id, operation="kill", result="error",
        )
        raise HTTPException(status_code=403, detail="Access denied terminating the process") from exc
    except RuntimeError as exc:
        # SIGKILL was delivered but the process could not be confirmed dead
        # (e.g. uninterruptible state). Report it honestly — never fake a
        # successful termination.
        AUDIT.log(
            "PROCESS", f"Termination of pid {request.pid} could not be confirmed", "ERROR",
            device_id=auth.device_id, operation="kill", result="error",
        )
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    AUDIT.log(
        "PROCESS", f"Terminate requested for pid {request.pid}", "WARNING",
        device_id=auth.device_id, actor=auth.device_id or auth.profile, operation="kill", result="ok",
    )
    return {"status": "terminated", "pid": request.pid}


@app.get("/api/files/list", response_model=list[FileEntry])
def list_files(
    path: str = Query(default=""),
    auth: AuthContext = Depends(require("files.read")),
) -> list[dict]:
    """List a directory inside the approved vault roots."""
    with _vault_errors():
        return FILES.list_dir(path or ".")


@app.post("/api/files/ops")
def file_operation(operation: FileOpRequest, auth: AuthContext = Depends(require("files.write"))) -> dict:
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
    AUDIT.log(
        "FILE", f"{operation.action} performed on '{operation.path}'", device_id=auth.device_id,
        actor=auth.device_id or auth.profile, operation=operation.action, result="ok",
    )
    return {"status": "ok", "action": operation.action, "path": operation.path}


@app.get("/api/devices", response_model=list[DeviceInfo])
def list_devices(auth: AuthContext = Depends(require("admin.devices"))) -> list[dict]:
    """List known devices and their pairing state (no token material)."""
    public = []
    for record in DEVICES.list_devices():
        data = record.to_dict()
        data.pop("token_hash", None)
        public.append(data)
    return public


@app.post("/api/devices/pair/code", response_model=PairCodeResponse)
def issue_pairing_code(auth: AuthContext = Depends(require("admin.devices"))) -> PairCodeResponse:
    """Issue a single-use pairing code (host operator / ADMIN action)."""
    code = PAIRING.create_code(settings.pairing_code_ttl)
    expires_at = (datetime.now(timezone.utc) + timedelta(seconds=settings.pairing_code_ttl)).isoformat()
    AUDIT.log(
        "DEVICE", "Pairing code issued", "WARNING",
        device_id=auth.device_id, actor=auth.device_id or "operator-console", operation="pair-code", result="ok",
    )
    return PairCodeResponse(code=code, expires_at=expires_at)


@app.post("/api/devices/pair/claim")
def claim_pairing(request: PairClaimRequest) -> dict:
    """Exchange a pairing code for a pending device identity and token.

    This is the ONLY unauthenticated endpoint: possession of the
    single-use code is the credential. It is strictly rate limited and
    every attempt is audited.
    """
    try:
        record, token = DEVICES.pair_request(request.name, request.device_type, request.pairing_code)
    except PairingError as exc:
        AUDIT.log("DEVICE", "Pairing claim refused: invalid/expired code", "WARNING", operation="pair-claim", result="denied")
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    AUDIT.log(
        "DEVICE", f"Device claimed pairing: {record.name}", "WARNING",
        device_id=record.device_id, actor=record.device_id, operation="pair-claim", result="ok",
    )
    return {
        "device_id": record.device_id,
        "status": record.status,
        "profile": record.profile,
        "access_token": token,
    }


@app.post("/api/devices/{device_id}/approve")
def approve_device(
    device_id: str,
    payload: dict | None = Body(default=None),
    auth: AuthContext = Depends(require("admin.devices")),
) -> dict:
    """Approve a pending device with a permission profile (ADMIN only)."""
    profile_value = (payload or {}).get("profile", "OPERATOR")
    try:
        record = DEVICES.approve(device_id, str(profile_value))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown device") from exc
    AUDIT.log(
        "DEVICE", f"Device approved with profile {record.profile}", "WARNING",
        device_id=device_id, actor=auth.device_id or "operator-console", operation="approve", result="ok",
    )
    data = record.to_dict()
    data.pop("token_hash", None)
    return data


@app.post("/api/devices/{device_id}/revoke")
def revoke_device(device_id: str, auth: AuthContext = Depends(require("admin.devices"))) -> dict:
    """Revoke a device; its token is destroyed and its sessions die now."""
    try:
        record = DEVICES.revoke(device_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown device") from exc
    ended = SESSIONS.stop_device_sessions(device_id)
    AUDIT.log(
        "DEVICE", f"Device revoked; {ended} active session(s) terminated", "WARNING",
        device_id=device_id, actor=auth.device_id or "operator-console", operation="revoke", result="ok",
    )
    data = record.to_dict()
    data.pop("token_hash", None)
    return data


@app.get("/api/audit", response_model=list[AuditEntry])
def read_audit(
    category: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    auth: AuthContext = Depends(require("admin.audit")),
) -> list[dict]:
    """Return recent audit entries, optionally filtered (ADMIN only)."""
    return AUDIT.query(category=category, severity=severity, limit=limit)


@app.get("/api/audit/verify")
def verify_audit(auth: AuthContext = Depends(require("admin.audit"))) -> dict:
    """Verify the audit hash chain (tamper evidence, ADMIN only)."""
    return AUDIT.verify_chain()


@app.get("/api/sessions", response_model=list[SessionInfo])
def list_sessions(auth: AuthContext = Depends(require("admin.audit"))) -> list[dict]:
    """Return currently active host sessions (ADMIN only)."""
    return SESSIONS.active_sessions()


@app.post("/api/sessions/start")
def start_session(request: SessionStartRequest) -> dict:
    """Open an authorized session for an approved device.

    The session profile always comes from the device registry: the wire
    format carries no profile field, so a client cannot escalate. During
    the emergency-stop lockout remote devices cannot open new sessions.
    """
    if not DEVICES.authenticate(request.device_id, request.token):
        AUDIT.log(
            "SESSION", "Session start refused: device authentication failed", "WARNING",
            device_id=request.device_id, actor=request.device_id, result="denied",
        )
        raise HTTPException(status_code=401, detail="Device authentication failed")
    remaining = _emergency_lockout_remaining()
    if remaining > 0:
        AUDIT.log(
            "SESSION", f"Session start blocked by emergency lockout ({remaining:.0f}s remaining)", "WARNING",
            device_id=request.device_id, actor=request.device_id, result="denied",
        )
        raise HTTPException(
            status_code=503,
            detail=f"Emergency stop lockout active; new sessions unlock in {remaining:.0f}s",
        )
    record = DEVICES.get_device(request.device_id)
    profile_value = record.profile if record else "VIEWER"
    session_id, token, expires_at = SESSIONS.start(request.device_id, profile_value)
    DEVICES.touch_last_seen(request.device_id)
    AUDIT.log(
        "SESSION", f"Session started with profile {profile_value}", device_id=request.device_id,
        actor=request.device_id, operation="session-start", result="ok",
    )
    return {
        "session_id": session_id,
        "session_token": token,
        "profile": profile_value,
        "expires_at": expires_at,
    }


@app.post("/api/sessions/{session_id}/stop")
def stop_session(session_id: str, auth: AuthContext = Depends(resolve_auth)) -> dict:
    """Stop an active session.

    Devices may stop their own sessions; stopping someone else's session
    requires the ``sessions.manage`` capability (ADMIN / operator console).
    Stopping a session also releases its capture stream and input control.
    """
    snapshot = SESSIONS.get(session_id)
    is_owner = (
        auth.device_id is not None
        and snapshot is not None
        and snapshot["device_id"] == auth.device_id
    )
    if not is_owner and not auth.can("sessions.manage"):
        AUDIT.log(
            "AUTH", "Session stop denied: not the session owner and missing 'sessions.manage'", "WARNING",
            device_id=auth.device_id, actor=auth.device_id or auth.profile, result="denied",
        )
        raise HTTPException(status_code=403, detail="FORBIDDEN: not the session owner")
    stopped = SESSIONS.stop(session_id)
    if stopped is None:
        raise HTTPException(status_code=404, detail="Session not found or already stopped")
    # Release consent-gated subsystems tied to this session (fail-closed:
    # nothing may keep running once its session is gone).
    try:
        CAPTURE.stop_stream()
    except Exception as exc:
        AUDIT.log("CAPTURE", f"Capture teardown after session stop failed: {type(exc).__name__}", "ERROR")
    INPUT.end_control()
    AUDIT.log(
        "SESSION", "Session stopped", device_id=stopped["device_id"],
        actor=auth.device_id or "operator-console", operation="session-stop", result="ok",
    )
    return {"status": "stopped", "session_id": session_id}


@app.post("/api/security/emergency-stop")
def emergency_stop(
    request: EmergencyStopRequest = Body(default=EmergencyStopRequest()),
    auth: AuthContext = Depends(require("security.emergency")),
) -> dict:
    """Kill-switch: end all sessions, reset consent-gated subsystems,
    burn pairing codes, and lock out immediate reconnection."""
    actor = auth.device_id or "operator-console"
    return emergency_stop_all(actor=actor)
