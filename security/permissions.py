"""Permission profiles and capability checks for TEKA EYE sessions.

Default capability mapping:

- VIEWER: view metrics and processes.
- OPERATOR: VIEWER plus read/write access to vault files.
- CONTROLLER: OPERATOR plus remote input control and desktop viewing.
- ADMIN: CONTROLLER plus device administration, audit access, and the
  emergency-stop kill switch.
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
        operator = base | {"files.read", "files.write"}
        if self is PermissionProfile.OPERATOR:
            return operator
        controller = operator | {"input.control", "desktop.view"}
        if self is PermissionProfile.CONTROLLER:
            return controller
        return controller | {"admin.devices", "admin.audit", "security.emergency"}

    @classmethod
    def from_value(cls, value: str) -> "PermissionProfile":
        """Parse a case-insensitive profile name; raises ValueError on unknown."""
        try:
            return cls(str(value).upper())
        except ValueError:
            valid = ", ".join(member.value for member in cls)
            raise ValueError(f"Unknown permission profile {value!r}; expected one of: {valid}") from None


class PermissionMatrix:
    """Checks capability grants for permission profiles."""

    def can(self, profile: PermissionProfile | str, capability: str) -> bool:
        """Return True when the profile grants the capability."""
        resolved = profile if isinstance(profile, PermissionProfile) else PermissionProfile.from_value(str(profile))
        return capability in resolved.to_capabilities()


DEFAULT_MATRIX = PermissionMatrix()
