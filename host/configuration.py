"""Host application configuration.

Plain pydantic settings model populated from ``TEKA_EYE_*`` environment
variables (optionally via a local ``.env`` file) with safe defaults.
The host defaults to loopback-only binding; LAN exposure requires an
explicit opt-in flag, enforced by a model validator.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator

ENV_PREFIX = "TEKA_EYE_"
LOOPBACK_ADDRESSES = {"127.0.0.1", "localhost", "::1"}
DEFAULT_VAULT_ROOT = "TekaEyeVault"


class HostSettings(BaseModel):
    """Runtime settings for the TEKA EYE host process."""

    host_port: int = Field(default=8787, ge=1, le=65535)
    bind_address: str = "127.0.0.1"
    allow_lan: bool = False
    vault_roots: list[str] = Field(
        default_factory=lambda: [str(Path.home() / DEFAULT_VAULT_ROOT)]
    )
    pairing_code_ttl: int = Field(default=600, ge=30)
    session_token_ttl: int = Field(default=3600, ge=60)
    data_dir: Path = Field(default_factory=lambda: Path.home() / ".teka_eye" / "data")
    log_dir: Path = Field(default_factory=lambda: Path.home() / ".teka_eye" / "logs")
    tls_cert_path: str | None = None
    tls_key_path: str | None = None

    @model_validator(mode="after")
    def _check_bind(self) -> "HostSettings":
        """Refuse non-loopback binding unless LAN exposure is explicit."""
        if not self.allow_lan and self.bind_address not in LOOPBACK_ADDRESSES:
            raise ValueError(
                "allow_lan must be true to bind a non-loopback address "
                f"(got {self.bind_address!r})"
            )
        return self

    @property
    def server_address(self) -> str:
        """Return the 'address:port' pair the API server listens on."""
        return f"{self.bind_address}:{self.host_port}"

    def ensure_dirs(self) -> None:
        """Create the data and log directories (fail fast on bad paths)."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "HostSettings":
        """Build settings from TEKA_EYE_* environment variables with defaults."""
        load_dotenv()
        env = os.environ

        def _int(name: str, default: int) -> int:
            raw = env.get(ENV_PREFIX + name)
            if raw is None:
                return default
            try:
                return int(raw)
            except ValueError:
                return default

        vaults_raw = env.get(ENV_PREFIX + "VAULT_ROOTS", "")
        vault_roots = [p.strip() for p in vaults_raw.split(os.pathsep) if p.strip()]
        if not vault_roots:
            vault_roots = [str(Path.home() / DEFAULT_VAULT_ROOT)]
        return cls(
            host_port=_int("PORT", 8787),
            bind_address=env.get(ENV_PREFIX + "BIND", "127.0.0.1"),
            allow_lan=env.get(ENV_PREFIX + "ALLOW_LAN", "0").strip().lower()
            in {"1", "true", "yes", "on"},
            vault_roots=vault_roots,
            pairing_code_ttl=_int("PAIRING_TTL", 600),
            session_token_ttl=_int("SESSION_TTL", 3600),
            data_dir=Path(env.get(ENV_PREFIX + "DATA_DIR", str(Path.home() / ".teka_eye" / "data"))),
            log_dir=Path(env.get(ENV_PREFIX + "LOG_DIR", str(Path.home() / ".teka_eye" / "logs"))),
            tls_cert_path=env.get(ENV_PREFIX + "TLS_CERT") or None,
            tls_key_path=env.get(ENV_PREFIX + "TLS_KEY") or None,
        )


@lru_cache(maxsize=1)
def get_settings() -> HostSettings:
    """Return the cached singleton settings instance."""
    return HostSettings.from_env()
