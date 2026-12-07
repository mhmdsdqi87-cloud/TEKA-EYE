"""Permission profiles and capability checks for TEKA EYE sessions.

This module is the single source of truth for authorization decisions.
Every privileged host endpoint resolves its caller through
``host.server.require(capability)`` which consults
``DEFAULT_MATRIX.can(profile, capability)`` here. Profiles are assigned
by the host operator at approval time and are never chosen by clients.

Capability vocabulary (least privilege, additive per tier):

==============  =========================================================
Capability      Meaning
==============  =========================================================
view.metrics    Read system telemetry (CPU, memory, disks, network).
view.processes  List running processes (read only).
files.read      List/read files inside the approved vault roots.
files.write     Mutate files inside the approved vault roots.
processes.manage Terminate non-protected user processes.
desktop.view    View the desktop (consent-gated capture only).
input.control   Inject mouse/keyboard input (consent-gated sessions only).
sessions.manage Terminate sessions that belong to other devices.
admin.devices   Issue pairing codes, list/approve/revoke devices.
admin.audit     Read and verify the audit trail.
security.emergency Trigger the emergency-stop kill switch.
==============  =========================================================

Tier mapping:

- ``VIEWER``     view.metrics, view.processes
- ``OPERATOR``   VIEWER + files.read, files.write, processes.manage
- ``CONTROLLER`` OPERATOR + desktop.view, input.control
- ``ADMIN``      CONTROLLER + sessions.manage, admin.devices, admin.audit,
                 security.emergency

The physical host operator working at the loopback console is mapped to
the virtual ``OPERATOR_CONSOLE`` identity which holds every capability:
presence at the machine is the strongest form of authorization TEKA EYE
recognizes, and it is validated by the network layer (source address),
not by any client-supplied field.
"""
from __future__ import annotations

from enum import Enum


class PermissionProfile(str, Enum):
    """Named permission tiers granted to approved devices."""

    VIEWER = "VIEWER"
    OPERATOR = "OPERATOR"
    CONTROLLER = "CONTROLLER"
    ADMIN = "ADMIN"

    def to_capabilities(self) -> set[str]:
        """Return the set of capabilities granted by this profile."""
        base = {"view.metrics", "view.processes"}
        if self is PermissionProfile.VIEWER:
            return set(base)
        operator = base | {"files.read", "files.write", "processes.manage"}
        if self is PermissionProfile.OPERATOR:
            return operator
        controller = operator | {"desktop.view", "input.control"}
        if self is PermissionProfile.CONTROLLER:
            return controller
        return controller | {
            "sessions.manage", "admin.devices", "admin.audit", "security.emergency",
        }

    @classmethod
    def from_value(cls, value: str) -> "PermissionProfile":
        """Parse a case-insensitive profile name; raises ValueError on unknown."""
        try:
            return cls(str(value).upper())
        except ValueError:
            valid = ", ".join(member.value for member in cls)
            raise ValueError(f"Unknown permission profile {value!r}; expected one of: {valid}") from None


OPERATOR_CONSOLE = "OPERATOR_CONSOLE"

ALL_CAPABILITIES: frozenset[str] = frozenset(
    {
        "view.metrics", "view.processes",
        "files.read", "files.write",
        "processes.manage",
        "desktop.view", "input.control",
        "sessions.manage",
        "admin.devices", "admin.audit",
        "security.emergency",
    }
)


def capabilities_for(profile: str | PermissionProfile | None) -> frozenset[str]:
    """Resolve a profile name (or the operator-console sentinel) to capabilities.

    Unknown profile names resolve to an empty capability set: authorization
    fails closed.
    """
    if profile is None:
        return frozenset()
    if isinstance(profile, PermissionProfile):
        return frozenset(profile.to_capabilities())
    if str(profile).upper() == OPERATOR_CONSOLE:
        return ALL_CAPABILITIES
    try:
        return frozenset(PermissionProfile.from_value(str(profile)).to_capabilities())
    except ValueError:
        return frozenset()


class PermissionMatrix:
    """Checks capability grants for permission profiles."""

    def can(self, profile: PermissionProfile | str, capability: str) -> bool:
        """Return True when the profile grants the capability."""
        resolved = profile if isinstance(profile, PermissionProfile) else PermissionProfile.from_value(str(profile))
        return capability in resolved.to_capabilities()


DEFAULT_MATRIX = PermissionMatrix()
