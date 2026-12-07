"""TLS helpers for LAN-only HTTPS on the TEKA EYE host.

The self-signed certificate generated here exists purely to protect
local-network transport between the host and paired devices. It is not
a substitute for a publicly trusted CA certificate and must never be
used for public internet endpoints (the product has none).
"""
from __future__ import annotations

import ipaddress
import os
import ssl
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from cryptography.x509.oid import NameOID

CERT_VALIDITY_DAYS = 825
RSA_KEY_SIZE = 2048


def ensure_self_signed_cert(cert_path: str | Path, key_path: str | Path, hostname: str = "teka-eye.local") -> bool:
    """Generate an RSA-2048 self-signed host certificate when missing.

    The certificate is valid for 825 days and carries the hostname plus
    the loopback address in its Subject Alternative Names. Returns True
    when a new certificate was written and False when existing files
    were reused.
    """
    cert_file = Path(cert_path)
    key_file = Path(key_path)
    if cert_file.exists() and key_file.exists():
        return False
    key = rsa.generate_private_key(public_exponent=65537, key_size=RSA_KEY_SIZE)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
    now = datetime.now(timezone.utc)
    san = x509.SubjectAlternativeName(
        [
            x509.DNSName(hostname),
            x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
        ]
    )
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=CERT_VALIDITY_DAYS))
        .add_extension(san, critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_bytes(
        key.private_bytes(Encoding.PEM, PrivateFormat.TraditionalOpenSSL, NoEncryption())
    )
    cert_file.write_bytes(certificate.public_bytes(Encoding.PEM))
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return True


def make_ssl_context(cert_path: str | Path, key_path: str | Path) -> ssl.SSLContext:
    """Build a server-side SSL context restricted to TLS 1.2 and above."""
    cert_file = Path(cert_path)
    key_file = Path(key_path)
    if not cert_file.exists() or not key_file.exists():
        raise FileNotFoundError("TLS certificate and key files must exist before creating an SSL context")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile=str(cert_file), keyfile=str(key_file))
    return context
