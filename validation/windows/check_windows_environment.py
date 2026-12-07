"""TEKA EYE — Windows environment prerequisite check.

Run this FIRST on the real Windows machine:

    py -3 check_windows_environment.py

It verifies everything the validation scenarios need and prints a
PASS/FAIL sheet plus fix hints. Exit code 0 = ready to validate.
"""
from __future__ import annotations

import importlib
import socket
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

REQUIRED = ["fastapi", "uvicorn", "httpx", "psutil", "cryptography", "pydantic", "dotenv"]
OPTIONAL = ["PySide6"]  # GUI console: optional for API-plane validation


def check(name: str, ok: bool, detail: str) -> bool:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return ok


def main() -> int:
    print("TEKA EYE — Windows environment check")
    print(f"  python : {sys.version.split()[0]} ({sys.executable})")
    ok = True

    ok &= check("python-3.10+", sys.version_info >= (3, 10), "required by the host and validation harness")

    for module in REQUIRED:
        try:
            importlib.import_module(module)
            ok &= check(f"dep:{module}", True, "importable")
        except ImportError as exc:
            ok &= check(f"dep:{module}", False, f"missing ({exc}); install with: py -3 -m pip install {module}")

    for module in OPTIONAL:
        try:
            importlib.import_module(module)
            print(f"  [PASS] dep:{module} — importable (GUI console available)")
        except ImportError:
            print(f"  [NOTE] dep:{module} — not installed; API-plane validation still runs, "
                  "the desktop GUI console will not")

    for port in (8787, 8791, 8792, 8793, 8795):
        free = False
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind(("127.0.0.1", port))
                free = True
        except OSError:
            pass
        ok &= check(f"port:{port}", free, "free" if free else "in use — close the process holding it")

    sandbox = Path(tempfile.gettempdir()) / "teka-validation"
    try:
        sandbox.mkdir(parents=True, exist_ok=True)
        probe = sandbox / ".write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        ok &= check("sandbox-writable", True, str(sandbox))
    except OSError as exc:
        ok &= check("sandbox-writable", False, f"{sandbox}: {exc}")

    ok &= check("project-found", (PROJECT_ROOT / "host" / "server.py").exists(), str(PROJECT_ROOT))

    print()
    print("Windows Defender note: if the host fails to spawn or the SIGKILL-equivalent")
    print("kill is blocked, add the project folder to Defender exclusions and re-run.")
    print("Firewall note: Windows may prompt for network access once per python.exe;")
    print("allow PRIVATE networks only — TEKA EYE is LAN software.")
    print()
    print("READY." if ok else "NOT READY — fix the FAIL lines above, then re-run.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
