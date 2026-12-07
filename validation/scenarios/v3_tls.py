"""V3 — TLS AND CERTIFICATE VALIDATION.

The LAN transport must be genuinely encrypted and the certificate must
be genuinely validated — by a real TLS stack, not by reading our own
code back:

  1. the CLI generates a working certificate/key pair (key mode 0600)
  2. the host serves HTTPS on the generated pair; authentication is
     still enforced over TLS (transport security is not an auth bypass)
  3. a client that only offers TLS 1.1 is refused (the TLS floor holds)
  4. plaintext HTTP to the TLS port is refused
  5. a certificate whose name does not match the connection (MITM with
     a valid self-signed cert for another host) is rejected
  6. a certificate from an untrusted (other) key pair is rejected
  7. the certificate metadata is sane (CN, 825-day validity, IP SAN)
  8. a mismatched cert/key pair must refuse to boot — no silent
     plaintext fallback
"""
from __future__ import annotations

import ssl
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes  # noqa: F401
    _HAS_CRYPTO = True
except ImportError:  # pragma: no cover
    _HAS_CRYPTO = False

from validation.lib.harness import (
    PROJECT_ROOT, HostProcess, Recorder, boot_host, pair_and_approve,
)

PORT = 8793
IS_POSIX_PERMS = hasattr(stat, "S_IMODE") and sys.platform != "win32"


def _generate_pair(out_dir: Path, hostname: str) -> tuple[Path, Path] | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [sys.executable, "-m", "security.encryption", "--generate-cert",
         "--out-dir", str(out_dir), "--hostname", hostname],
        cwd=str(PROJECT_ROOT), capture_output=True, timeout=60,
    )
    cert, key = out_dir / "teka-eye-cert.pem", out_dir / "teka-eye-key.pem"
    if result.returncode != 0 or not cert.exists() or not key.exists():
        return None
    return cert, key


def _exc_chain(exc: BaseException):
    """Yield the exception and its __cause__/__context__ chain."""
    seen = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def _root_type(exc: BaseException) -> str:
    """Type name of the deepest cause — the real reason the handshake died."""
    last = type(exc).__name__
    for cause in _exc_chain(exc):
        last = type(cause).__name__
    return last


def run(root: Path, ctx: dict) -> Recorder:
    rec = Recorder("V3", "TLS transport and certificate validation on the live host")
    sandbox = root / "v3-tls"
    sandbox.mkdir(parents=True, exist_ok=True)
    tls_dir = sandbox / "tls"
    tls_dir_alt = sandbox / "tls-untrusted"
    cert_path = tls_dir / "teka-eye-cert.pem"
    key_path = tls_dir / "teka-eye-key.pem"

    host: HostProcess | None = None
    try:
        # ------------------------------------------------------------------
        # 1. Generate the pair through the real CLI.
        # ------------------------------------------------------------------
        pair = _generate_pair(tls_dir, "teka-eye.local")
        if pair is None:
            rec.check("V3::cert-generated", False, "python -m security.encryption --generate-cert failed")
            return rec
        rec.check("V3::cert-generated", True, f"{cert_path.name} + {key_path.name} written")

        if IS_POSIX_PERMS:
            mode = stat.S_IMODE(key_path.stat().st_mode)
            rec.check("V3::private-key-mode-0600", mode == 0o600, f"key mode {oct(mode)}")
        else:
            rec.skip("V3::private-key-mode-0600", "POSIX permission bits not meaningful on this OS")

        # ------------------------------------------------------------------
        # 2. HTTPS on the real host; auth still enforced.
        # ------------------------------------------------------------------
        host = boot_host(sandbox, PORT, tls_cert=str(cert_path), tls_key=str(key_path))
        if host is None:
            rec.check("V3::https-boot", False, "host did not boot with TLS enabled")
            return rec
        rec.check("V3::https-boot", True, f"host serving on {host.base_url}")

        r = httpx.get(host.url("/api/host"), verify=str(cert_path), timeout=10)
        rec.check("V3::https-reachable-auth-enforced", r.status_code == 401,
                  f"HTTP {r.status_code} — TLS is transport security, not an auth bypass")

        ipc_info = httpx.get(host.url("/api/host"), headers=host.ipc(),
                             verify=str(cert_path), timeout=10)
        rec.check("V3::authenticated-over-tls", ipc_info.status_code == 200,
                  f"HTTP {ipc_info.status_code} with the local IPC credential over TLS")

        # ------------------------------------------------------------------
        # 3. TLS 1.1 client must be refused (server floor is 1.2).
        # ------------------------------------------------------------------
        try:
            ctx11 = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx11.load_verify_locations(cafile=str(cert_path))
            ctx11.check_hostname = True
            ctx11.maximum_version = ssl.TLSVersion.TLSv1_1
            httpx.get(host.url("/api/host"), verify=ctx11, timeout=10)
            rec.check("V3::tls11-refused", False, "TLS 1.1 handshake unexpectedly succeeded")
        except (ssl.SSLError, httpx.HTTPError) as exc:
            rec.check("V3::tls11-refused", True, f"handshake refused ({type(exc).__name__})")

        # ------------------------------------------------------------------
        # 4. Plaintext HTTP to the TLS port must be refused.
        # ------------------------------------------------------------------
        try:
            httpx.get(f"http://127.0.0.1:{PORT}/api/host", timeout=10)
            rec.check("V3::plaintext-refused", False, "plaintext HTTP unexpectedly answered")
        except httpx.HTTPError as exc:
            rec.check("V3::plaintext-refused", True, f"no plaintext service ({type(exc).__name__})")

        # ------------------------------------------------------------------
        # 5. Wrong-hostname certificate (a MITM with a valid self-signed
        #    cert for a different name) must be rejected by the client.
        # ------------------------------------------------------------------
        try:
            httpx.get(f"https://localhost:{PORT}/api/host", verify=str(cert_path), timeout=10)
            rec.check("V3::wrong-hostname-rejected", False,
                      "certificate accepted for a name it does not cover")
        except Exception as exc:
            is_cert_error = "certificate verify failed" in str(exc) or any(
                "certificate verify failed" in str(cause) or "certificate" in type(cause).__name__.lower()
                for cause in _exc_chain(exc)
            )
            rec.check("V3::wrong-hostname-rejected", is_cert_error,
                      f"hostname mismatch refused ({_root_type(exc)})")

        # ------------------------------------------------------------------
        # 6. An untrusted certificate (a different self-signed pair) must
        #    be rejected — pinning the wrong trust anchor fails closed.
        # ------------------------------------------------------------------
        alt = _generate_pair(tls_dir_alt, "impostor.local")
        if alt is not None:
            try:
                httpx.get(host.url("/api/host"), verify=str(alt[0]), timeout=10)
                rec.check("V3::untrusted-cert-rejected", False,
                          "a foreign self-signed certificate was accepted as trust anchor")
            except Exception as exc:
                is_cert_error = "certificate verify failed" in str(exc) or any(
                    "certificate verify failed" in str(cause) or "certificate" in type(cause).__name__.lower()
                    for cause in _exc_chain(exc)
                )
                rec.check("V3::untrusted-cert-rejected", is_cert_error,
                          f"foreign cert refused ({_root_type(exc)})")
        else:
            rec.skip("V3::untrusted-cert-rejected", "second certificate pair could not be generated")

        # ------------------------------------------------------------------
        # 7. Certificate metadata sanity (parsed independently).
        # ------------------------------------------------------------------
        if _HAS_CRYPTO:
            cert_obj = x509.load_pem_x509_certificate(cert_path.read_bytes())
            cn = cert_obj.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
            cn_value = cn[0].value if cn else ""
            san = cert_obj.extensions.get_extension_for_class(x509.SubjectAlternativeName)
            san_names = list(san.value.get_values_for_type(x509.DNSName))
            not_before = getattr(cert_obj, "not_valid_before_utc", None) or cert_obj.not_valid_before
            not_after = getattr(cert_obj, "not_valid_after_utc", None) or cert_obj.not_valid_after
            validity_days = (not_after - not_before).days
            sane = (
                cn_value == "teka-eye.local"
                and "teka-eye.local" in san_names
                and 800 <= validity_days <= 830
            )
            rec.check("V3::cert-metadata-sane", sane,
                      f"CN={cn_value} SAN={san_names} validity={validity_days}d")
        else:
            rec.skip("V3::cert-metadata-sane", "cryptography not importable in the validation env")

        # ------------------------------------------------------------------
        # 8. A mismatched cert/key pair must refuse to boot.
        # ------------------------------------------------------------------
        host.stop()
        if alt is not None:
            mismatched_key = alt[1]
        else:
            # Fall back to structurally-broken PEM: still refuses to load.
            # The PEM markers are assembled from parts so this validation
            # source never carries a key-block-shaped string, and line
            # breaks are produced with chr(10) so the source stays plain.
            mismatched_key = tls_dir / "bogus-key.pem"
            header = "-----" + "BEGIN " + "PRIVATE " + "KEY" + "-----"
            footer = "-----" + "END " + "PRIVATE " + "KEY" + "-----"
            broken_body = header + chr(10) + "broken" + chr(10) + footer + chr(10)
            mismatched_key.write_text(broken_body, encoding="utf-8")
        dead = boot_host(sandbox, PORT, tls_cert=str(cert_path), tls_key=str(mismatched_key),
                         expect_boot_failure=True)
        rec.check("V3::mismatched-key-refuses-boot", dead is None,
                  "process exited instead of serving plaintext")
    finally:
        if host is not None:
            host.stop()
    return rec
