"""TEKA EYE — REAL ENVIRONMENT VALIDATION harness.

Shared infrastructure for the validation scenarios. Every scenario drives
a REAL host process (uvicorn + host.server:app) in an isolated sandbox
directory on its own port, then injects genuine failures:

* SIGKILL of the live process (crash, no cleanup, no shutdown hooks)
* power-loss style truncation of the audit file at the byte level
* an unreachable / permanently hung TCP peer standing in for the host
* oversized uploads and request floods

Nothing here is simulated at the protocol level: all assertions run
against live HTTP responses of the real host (and, for the error-path
scenario, the real Control Center). A scenario NEVER aborts on the first
failure — every check is recorded so one run yields the complete truth,
and the orchestrator writes an auditable JSON + Markdown report.
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BOOT_TIMEOUT_SECONDS = 30.0
DEFAULT_CONSOLE_URL = "http://127.0.0.1:3000"
DEFAULT_OPERATOR_PIN = "739114"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def platform_name() -> str:
    return f"{os.uname().sysname} {os.uname().release}" if hasattr(os, "uname") else sys.platform


# ---------------------------------------------------------------------------
# Recording
# ---------------------------------------------------------------------------


@dataclass
class CheckResult:
    name: str
    status: str  # PASS | FAIL | SKIP
    detail: str = ""
    evidence: dict = field(default_factory=dict)


class Recorder:
    """Collects every check of one scenario without aborting the run."""

    def __init__(self, scenario_id: str, title: str) -> None:
        self.scenario_id = scenario_id
        self.title = title
        self.results: list[CheckResult] = []
        self.started_at = utc_now_iso()
        self.finished_at = ""
        self.notes: list[str] = []

    def check(self, name: str, ok: bool, detail: str = "", **evidence) -> bool:
        status = "PASS" if ok else "FAIL"
        self.results.append(CheckResult(name, status, detail, dict(evidence)))
        mark = "[PASS]" if ok else "[FAIL]"
        print(f"    {mark} {name}" + (f" — {detail}" if detail else ""))
        return ok

    def skip(self, name: str, detail: str) -> None:
        self.results.append(CheckResult(name, "SKIP", detail, {}))
        print(f"    [SKIP] {name}  — {detail}")

    def note(self, message: str) -> None:
        self.notes.append(message)
        print(f"    [NOTE] {message}")

    @property
    def failed(self) -> bool:
        return any(r.status == "FAIL" for r in self.results)

    def counts(self) -> dict:
        passed = sum(1 for r in self.results if r.status == "PASS")
        failed = sum(1 for r in self.results if r.status == "FAIL")
        skipped = sum(1 for r in self.results if r.status == "SKIP")
        verdict = "FAIL" if failed else ("PASS" if skipped == 0 else "PASS_WITH_SKIPS")
        return {
            "passed": passed, "failed": failed, "skipped": skipped,
            "total": len(self.results), "verdict": verdict,
        }

    def finish(self) -> dict:
        self.finished_at = utc_now_iso()
        payload = {
            "id": self.scenario_id,
            "title": self.title,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            **self.counts(),
            "notes": list(self.notes),
            "checks": [vars(r) for r in self.results],
        }
        return payload


# ---------------------------------------------------------------------------
# The real host process under test
# ---------------------------------------------------------------------------


class HostProcess:
    """A live TEKA EYE host API process with its sandbox environment."""

    def __init__(self, proc: subprocess.Popen, port: int, scheme: str, data_dir: Path,
                 log_dir: Path, vault_dir: Path, ipc_secret: str) -> None:
        self.proc = proc
        self.port = port
        self.scheme = scheme
        self.base_url = f"{scheme}://127.0.0.1:{port}"
        self.data_dir = data_dir
        self.log_dir = log_dir
        self.vault_dir = vault_dir
        self.ipc_secret = ipc_secret

    def ipc(self) -> dict:
        """Headers identifying the caller as the co-located operator console."""
        return {"Authorization": f"Bearer {self.ipc_secret}"}

    def url(self, path: str) -> str:
        return self.base_url + path

    def is_running(self) -> bool:
        return self.proc.poll() is None

    def rss_mb(self) -> float:
        """Resident memory of the host process in MiB (platform-aware)."""
        try:
            import psutil

            return psutil.Process(self.proc.pid).memory_info().rss / (1024 * 1024)
        except Exception:
            return -1.0

    def kill9(self) -> bool:
        """SIGKILL the host — the honest 'power was pulled' crash."""
        try:
            if hasattr(os, "kill"):
                os.kill(self.proc.pid, 9)
            else:  # Windows: TerminateProcess is the forceful equivalent
                self.proc.kill()
            self.proc.wait(timeout=10)
            return True
        except (ProcessLookupError, subprocess.TimeoutExpired, OSError):
            return False

    def stop(self) -> None:
        """Graceful stop with a forceful fallback."""
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=8)


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def wait_port_free(port: int, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if port_free(port):
            return True
        time.sleep(0.2)
    return False


def boot_host(
    sandbox: Path,
    port: int,
    ipc_secret: str | None = None,
    *,
    tls_cert: str | None = None,
    tls_key: str | None = None,
    expect_boot_failure: bool = False,
    boot_timeout: float = BOOT_TIMEOUT_SECONDS,
) -> HostProcess | None:
    """Boot a REAL host API process in an isolated sandbox.

    Returns the HostProcess when the API answered (200/401/403 = the
    server is up and guarded), or None on boot failure / timeout. With
    ``expect_boot_failure=True`` the caller asserts a refuse-to-boot
    condition: the function returns None after observing the process
    die (or never open a listener) instead of waiting for readiness.
    """
    data_dir = sandbox / "data"
    log_dir = sandbox / "logs"
    vault_dir = sandbox / "vault"
    for directory in (data_dir, log_dir, vault_dir):
        directory.mkdir(parents=True, exist_ok=True)
    secret = ipc_secret or secrets.token_urlsafe(32)

    env = os.environ.copy()
    env.update(
        TEKA_EYE_SPLASH="0",
        TEKA_EYE_BIND="127.0.0.1",
        TEKA_EYE_ALLOW_LAN="0",
        TEKA_EYE_PORT=str(port),
        TEKA_EYE_DATA_DIR=str(data_dir),
        TEKA_EYE_LOG_DIR=str(log_dir),
        TEKA_EYE_VAULT_ROOTS=str(vault_dir),
        TEKA_EYE_LOCAL_IPC_SECRET=secret,
    )
    if tls_cert and tls_key:
        env["TEKA_EYE_TLS_CERT"] = tls_cert
        env["TEKA_EYE_TLS_KEY"] = tls_key

    scheme = "https" if (tls_cert and tls_key) else "http"
    cmd = [
        sys.executable, "-m", "uvicorn", "host.server:app",
        "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning",
    ]
    if tls_cert and tls_key:
        cmd += ["--ssl-certfile", tls_cert, "--ssl-keyfile", tls_key]

    out = open(log_dir / "uvicorn.out", "ab")
    proc = subprocess.Popen(
        cmd, cwd=str(PROJECT_ROOT), env=env, stdout=out, stderr=subprocess.STDOUT,
    )
    host = HostProcess(proc, port, scheme, data_dir, log_dir, vault_dir, secret)

    if expect_boot_failure:
        # A misconfigured host must refuse to run rather than fall back
        # to plaintext / unguarded serving. Wait for a hard exit.
        try:
            code = proc.wait(timeout=boot_timeout)
            print(f"    [BOOT] process exited with code {code} (refused to boot)")
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        return None

    deadline = time.monotonic() + boot_timeout
    probe = f"{host.base_url}/api/host"
    # For TLS hosts the self-signed pair is not in any trust store, so
    # the readiness probe skips certificate verification: readiness means
    # 'the real TLS server answers', not 'the cert is publicly trusted'.
    probe_verify: bool | str = False if scheme == "https" else True
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            print(f"    [BOOT] host process died during boot; see {log_dir / 'uvicorn.out'}")
            return None
        try:
            r = httpx.get(probe, timeout=2, verify=probe_verify)
            if r.status_code in (200, 401, 403, 429):
                return host
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    host.stop()
    print(f"    [BOOT] host did not become ready within {boot_timeout:.0f}s")
    return None


# ---------------------------------------------------------------------------
# Common operator flows over the live API
# ---------------------------------------------------------------------------


def pair_and_approve(host: HostProcess, name: str, profile: str,
                     device_type: str = "laptop") -> tuple[str, str]:
    """Claim a pairing code and approve the device (operator IPC plane)."""
    code = httpx.post(host.url("/api/devices/pair/code"), headers=host.ipc(),
                      timeout=10).json()["code"]
    claim = httpx.post(
        host.url("/api/devices/pair/claim"),
        json={"pairing_code": code, "name": name, "device_type": device_type},
        timeout=10,
    ).json()
    device_id, token = claim["device_id"], claim["access_token"]
    httpx.post(f"{host.url('/api/devices')}/{device_id}/approve",
               json={"profile": profile}, headers=host.ipc(), timeout=10)
    return device_id, token


def start_session(host: HostProcess, device_id: str, token: str) -> dict:
    r = httpx.post(host.url("/api/sessions/start"),
                   json={"device_id": device_id, "token": token}, timeout=10)
    return {"status": r.status_code, **_safe_json(r)}


def _safe_json(r: httpx.Response) -> dict:
    try:
        payload = r.json()
        return payload if isinstance(payload, dict) else {"raw": payload}
    except Exception:
        return {}


def verify_chain(host: HostProcess) -> dict:
    r = httpx.get(host.url("/api/audit/verify"), headers=host.ipc(), timeout=15)
    return _safe_json(r)


# ---------------------------------------------------------------------------
# A TCP blackhole: accepts connections and never answers (hung host)
# ---------------------------------------------------------------------------


class BlackholeListener:
    """Listens on a port, accepts, and never responds — a hung host."""

    def __init__(self, port: int) -> None:
        self._port = port
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()

    def start(self) -> bool:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", self._port))
            sock.listen(8)
        except OSError:
            return False
        self._sock = sock

        def _hang() -> None:
            sock.settimeout(0.5)
            while not self._stopping.is_set():
                try:
                    conn, _ = sock.accept()
                    # Accept and hold the connection open, never reply:
                    # the client request must hit its own timeout.
                    conn.settimeout(0.5)
                    while not self._stopping.is_set():
                        time.sleep(0.2)
                except (OSError, TimeoutError):
                    continue

        self._thread = threading.Thread(target=_hang, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stopping.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Control Center (operator console) plane helpers
# ---------------------------------------------------------------------------


def console_login(console_url: str, pin: str) -> httpx.Client | None:
    """Log into the running Control Center; returns an authenticated client."""
    client = httpx.Client(base_url=console_url, timeout=40)
    try:
        status = client.get("/api/operator/status").json()
        login = client.post("/api/operator/setup", json={"pin": pin})
        if login.status_code != 200:
            return None
        cookie_value = ""
        for name, value in login.cookies.items():
            if name == "teka_cc_session":
                cookie_value = value
        if not cookie_value:
            return None
        client.headers["Cookie"] = f"teka_cc_session={cookie_value}"
        return client
    except httpx.HTTPError:
        return None


def read_ipc_secret_from_env() -> str | None:
    """Read TEKA_EYE_LOCAL_IPC_SECRET from the project .env (co-located mode).

    The running Control Center authenticates to the host with the secret
    in its .env; a validation host that must accept console traffic (the
    error-path scenario) uses exactly that secret.
    """
    env_path = PROJECT_ROOT / ".env"
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("TEKA_EYE_LOCAL_IPC_SECRET="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    except OSError:
        pass
    return None
