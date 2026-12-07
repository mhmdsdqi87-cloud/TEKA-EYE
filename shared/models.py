"""Pydantic models matching the TEKA EYE Control Center API contract.

Request models reject unknown fields so malformed clients fail fast.
Response models mirror the exact JSON shapes produced by host/server.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class HostInfo(BaseModel):
    """Host identity and connection details."""

    name: str
    platform: str
    os_version: str
    host_version: str
    address: str
    port: int
    lan_allowed: bool
    vault_roots: list[str] = Field(default_factory=list)
    uptime_seconds: Optional[float] = None


class MetricsSnapshot(BaseModel):
    """Full system metrics snapshot produced by core.system_monitor."""

    captured_at: str
    cpu: dict[str, Any]
    memory: dict[str, Any]
    disks: list[dict[str, Any]]
    network: dict[str, Any]
    uptime_seconds: float
    battery: Optional[dict[str, Any]] = None
    gpu: Optional[dict[str, Any]] = None
    os: dict[str, Any] = Field(default_factory=dict)


class ProcessInfo(BaseModel):
    """One entry of the running-process list."""

    pid: int
    ppid: int
    name: str
    username: Optional[str] = None
    status: str
    cpu_percent: float
    memory_percent: float
    create_time: Optional[float] = None
    protected: bool = False


class ProcessKillRequest(BaseModel):
    """Request to terminate a process by pid.

    Deliberately carries NO override flag: the protected-process policy
    is a server-side decision and can never be altered by request
    parameters. Protected targets are always refused over the API.
    """

    model_config = ConfigDict(extra="forbid")

    pid: int = Field(ge=1)


class FileEntry(BaseModel):
    """A single directory entry inside an approved vault root."""

    name: str
    kind: str
    size: int
    mtime: float
    path: Optional[str] = None


class FileOpRequest(BaseModel):
    """Sandboxed file operation request."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["mkdir", "rename", "delete", "copy", "move"]
    path: str
    destination: Optional[str] = None


class DeviceInfo(BaseModel):
    """Public view of a paired (or pending) device. Never carries token material."""

    device_id: str
    name: str
    device_type: str
    status: str
    profile: str
    last_seen: str = ""


class PairCodeResponse(BaseModel):
    """A single-use pairing code issued by the host operator."""

    code: str
    expires_at: str


class PairClaimRequest(BaseModel):
    """Device-side claim of a pairing code."""

    model_config = ConfigDict(extra="forbid")

    pairing_code: str
    name: str
    device_type: str


class SessionStartRequest(BaseModel):
    """Request to open an authorized session for an approved device.

    Deliberately carries NO profile field: the session profile is always
    the profile the host operator assigned to the device in the
    registry. Clients cannot escalate their own privileges.
    """

    model_config = ConfigDict(extra="forbid")

    device_id: str
    token: str


class AuditEntry(BaseModel):
    """One structured, chain-linked audit record."""

    timestamp: str
    category: str
    severity: str
    message: str
    device_id: Optional[str] = None
    actor: Optional[str] = None
    operation: Optional[str] = None
    result: Optional[str] = None
    prev_hash: Optional[str] = None
    entry_hash: Optional[str] = None


class SessionInfo(BaseModel):
    """Public view of one active host session (no token material)."""

    session_id: str
    device_id: str
    profile: str
    started_at: str


class EmergencyStopRequest(BaseModel):
    """Empty kill-switch body; extra fields are rejected."""

    model_config = ConfigDict(extra="forbid")
