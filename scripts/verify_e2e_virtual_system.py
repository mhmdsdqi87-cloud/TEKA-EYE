"""TEKA EYE — end-to-end verification against a live virtual system.

This harness stands up the REAL host API (uvicorn + host.server) with an
isolated data directory, then drives the complete operator/device journey
over HTTP exactly as a LAN deployment would:

  Phase 0  boot the real host and wait for readiness
  Phase 1  unauthenticated attack surface (remote + loopback + CSRF + replay)
  Phase 2  operator console plane  (PIN setup -> login -> pair -> approve)
  Phase 3  host-plane remote control (session, metrics, processes, vault)
  Phase 4  least privilege (VIEWER denials, revocation kills live sessions)
  Phase 5  audit hash-chain integrity (verify + live tamper detection)
  Phase 6  emergency stop through the console (host ack + reconnect lockout)

Run:  python3 scripts/verify_e2e_virtual_system.py
Exit code 0 means every check passed; any FAIL aborts with a non-zero code.
No result in this script is simulated — every assertion is against live
HTTP responses of the real host and console processes.
"""
from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
E2E_ROOT = Path("/tmp/teka-e2e")
DATA_DIR = E2E_ROOT / "data"
LOG_DIR = E2E_ROOT / "logs"
VAULT_DIR = E2E_ROOT / "vault"

# One shared local IPC secret for BOTH the host process and the console
# (the documented co-located deployment path; the console reads it from
# its .env, the host from its environment).
LOCAL_IPC_SECRET = os.environ.get("E2E_LOCAL_IPC_SECRET") or secrets.token_urlsafe(32)

HOST_LAN_URL = os.environ.get("E2E_HOST_LAN_URL", "http://21.0.12.55:8787")
HOST_LOOP_URL = "http://127.0.0.1:8787"
CONSOLE_URL = os.environ.get("E2E_CONSOLE_URL", "http://127.0.0.1:3000")
OPERATOR_PIN = "739114"

RESULTS: list[tuple[str, str]] = []  # (name, status)


def check(name: str, ok: bool, detail: str = "") -> None:
    status = "PASS" if ok else "FAIL"
    RESULTS.append((name, status))
    print(f"  [{status}] {name}" + (f"  — {detail}" if detail else ""))
    if not ok:
        raise SystemExit(f"E2E verification failed at: {name} {detail}")


def skip(name: str, detail: str) -> None:
    RESULTS.append((name, "SKIP"))
    print(f"  [SKIP] {name}  — {detail}")


# ---------------------------------------------------------------------------
# Phase 0 — boot the real host
# ---------------------------------------------------------------------------

def boot_host() -> subprocess.Popen:
    env = os.environ.copy()
    env.update(
        TEKA_EYE_SPLASH="0",
        TEKA_EYE_BIND="0.0.0.0",
        TEKA_EYE_ALLOW_LAN="1",
        TEKA_EYE_PORT="8787",
        TEKA_EYE_DATA_DIR=str(DATA_DIR),
        TEKA_EYE_LOG_DIR=str(LOG_DIR),
        TEKA_EYE_VAULT_ROOTS=str(VAULT_DIR),
        TEKA_EYE_LOCAL_IPC_SECRET=LOCAL_IPC_SECRET,
    )
    out = open(LOG_DIR / "uvicorn.out", "ab")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "host.server:app",
         "--host", "0.0.0.0", "--port", "8787", "--log-level", "warning"],
        cwd=str(PROJECT_ROOT), env=env, stdout=out, stderr=subprocess.STDOUT,
    )
    deadline = time.time() + 30
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit(f"host process died during boot; see {LOG_DIR / 'uvicorn.out'}")
        try:
            r = httpx.get(HOST_LAN_URL + "/api/host", timeout=2)
            if r.status_code in (200, 401):
                return proc
        except httpx.HTTPError:
            pass
        time.sleep(0.4)
    proc.terminate()
    raise SystemExit("host did not become ready within 30s")


def phase0() -> None:
    print("\n=== PHASE 0 — boot the real TEKA EYE host ===")
    info = httpx.get(HOST_LAN_URL + "/api/host", timeout=5,
                     headers={"Authorization": f"Bearer {LOCAL_IPC_SECRET}"}).json()
    check("0::host-info", bool(info.get("name")) and bool(info.get("platform")),
          f"name={info.get('name')} platform={info.get('platform')} v{info.get('host_version')}")
    check("0::lan-exposed", info.get("lan_allowed") is True, "allow_lan active for the test")


# ---------------------------------------------------------------------------
# Phase 1 — unauthenticated attack surface (live probes)
# ---------------------------------------------------------------------------

def phase1() -> None:
    print("\n=== PHASE 1 — unauthenticated attack surface ===")
    r = httpx.get(HOST_LAN_URL + "/api/system/metrics", timeout=5)
    check("1::remote-no-token-refused", r.status_code == 401, f"HTTP {r.status_code}")

    # Bare loopback caller without a credential — the bypass that is now closed.
    r = httpx.get(HOST_LOOP_URL + "/api/system/metrics", timeout=5)
    check("1::loopback-no-token-refused", r.status_code == 401,
          f"HTTP {r.status_code} (bare loopback is no longer trusted)")

    r = httpx.get(HOST_LOOP_URL + "/api/system/metrics", timeout=5,
                  headers={"Authorization": "Bearer forged-token"})
    check("1::forged-token-refused", r.status_code == 401, f"HTTP {r.status_code}")

    # CSRF: cross-site origin on a mutating route (guard fires before authn).
    r = httpx.post(HOST_LAN_URL + "/api/security/emergency-stop", json={},
                   headers={"Origin": "https://evil.example"}, timeout=5)
    check("1::csrf-cross-site-blocked",
          r.status_code == 403 and r.json().get("error") == "CSRF_BLOCKED",
          f"HTTP {r.status_code}")

    r = httpx.post(HOST_LAN_URL + "/api/devices/pair/claim",
                   json={"pairing_code": "TEKA-ZZZZ-ZZZZ", "name": "ghost",
                         "device_type": "phone"}, timeout=5)
    check("1::bad-pairing-code-refused", r.status_code == 403, f"HTTP {r.status_code}")

    # Gateway open-proxy chain: previously an unauthenticated request through
    # the console gateway reached the host as 'loopback operator'.
    try:
        r = httpx.get("http://127.0.0.1:81/api/system/metrics",
                      params={"XTransformPort": "8787"}, timeout=6)
        check("1::gateway-proxy-chain-closed", r.status_code == 401,
              f"HTTP {r.status_code} through the gateway with no credential")
    except httpx.HTTPError as exc:
        skip("1::gateway-proxy-chain-closed", f"gateway unreachable from inside sandbox: {exc}")


# ---------------------------------------------------------------------------
# Phase 2 — operator console plane (PIN -> login -> pair -> approve)
# ---------------------------------------------------------------------------

def phase2() -> str:
    print("\n=== PHASE 2 — operator console plane ===")
    s = httpx.Client(base_url=CONSOLE_URL, timeout=20)

    status = s.get("/api/operator/status").json()
    if status.get("configured"):
        # /api/operator/setup is the single credential endpoint: it creates
        # the PIN on first run and verifies it (login) afterwards.
        login = s.post("/api/operator/setup", json={"pin": OPERATOR_PIN})
        check("2::operator-login", login.status_code == 200, f"HTTP {login.status_code}")
    else:
        setup = s.post("/api/operator/setup", json={"pin": OPERATOR_PIN})
        check("2::pin-setup", setup.status_code == 200, f"HTTP {setup.status_code}")
        # Wrong PIN afterwards must be refused.
        wrong = s.post("/api/operator/setup", json={"pin": "000000"})
        check("2::wrong-pin-refused", wrong.status_code in (401, 403), f"HTTP {wrong.status_code}")
        login = s.post("/api/operator/setup", json={"pin": OPERATOR_PIN})
        check("2::operator-login", login.status_code == 200, f"HTTP {login.status_code}")

    code_res = s.post("/api/devices/pair/code")
    check("2::pair-code-issued", code_res.status_code == 200, f"HTTP {code_res.status_code}")
    code = code_res.json()["code"]

    claim = httpx.post(CONSOLE_URL + "/api/devices/pair/claim",
                       json={"code": code, "name": "e2e-phone", "deviceType": "ANDROID"},
                       timeout=10)
    body = claim.json()
    check("2::device-claim", claim.status_code == 200 and body.get("status") == "PENDING",
          f"HTTP {claim.status_code} device={body.get('deviceId')}")

    replay = httpx.post(CONSOLE_URL + "/api/devices/pair/claim",
                        json={"code": code, "name": "replay", "deviceType": "ANDROID"},
                        timeout=10)
    check("2::pairing-code-single-use", replay.status_code == 403,
          f"HTTP {replay.status_code} (atomic burn)")

    device_id = body["deviceId"]
    approve = s.patch(f"/api/devices/{device_id}",
                      json={"action": "approve", "profile": "OPERATOR"})
    check("2::device-approved", approve.status_code == 200, f"HTTP {approve.status_code}")

    cookie = None
    raw_set_cookies = login.headers.get_list("set-cookie") if hasattr(login.headers, "get_list") else [
        login.headers.get("set-cookie", "")
    ]
    for value in raw_set_cookies:
        if value.startswith("teka_cc_session="):
            cookie = value.split(";")[0]
    check("2::operator-cookie-issued", bool(cookie), "HttpOnly session cookie captured")

    s.close()
    return cookie or ""


# ---------------------------------------------------------------------------
# Phase 3 — host-plane remote control (the golden path)
# ---------------------------------------------------------------------------

def phase3() -> tuple[str, str]:
    print("\n=== PHASE 3 — host-plane remote control ===")
    ipc = {"Authorization": f"Bearer {LOCAL_IPC_SECRET}"}

    code = httpx.post(HOST_LAN_URL + "/api/devices/pair/code", headers=ipc,
                      timeout=5).json()["code"]
    claim = httpx.post(HOST_LAN_URL + "/api/devices/pair/claim",
                       json={"pairing_code": code, "name": "e2e-remote",
                             "device_type": "phone"}, timeout=5).json()
    device_id, device_token = claim["device_id"], claim["access_token"]
    check("3::remote-device-claimed", claim["status"] == "PENDING", f"device={device_id}")

    approve = httpx.post(f"{HOST_LAN_URL}/api/devices/{device_id}/approve",
                         json={"profile": "OPERATOR"}, headers=ipc, timeout=5)
    check("3::remote-device-approved", approve.status_code == 200
          and approve.json()["status"] == "APPROVED", f"HTTP {approve.status_code}")

    session = httpx.post(HOST_LAN_URL + "/api/sessions/start",
                         json={"device_id": device_id, "token": device_token},
                         timeout=5).json()
    check("3::session-started", "session_token" in session,
          f"profile={session.get('profile')} session={str(session.get('session_id', ''))[:8]}…")
    session_token = session["session_token"]
    dev = {"Authorization": f"Bearer {session_token}"}

    host_info = httpx.get(HOST_LAN_URL + "/api/host", headers=dev, timeout=5)
    check("3::remote-host-info", host_info.status_code == 200,
          f"name={host_info.json().get('name')}")

    metrics = httpx.get(HOST_LAN_URL + "/api/system/metrics", headers=dev, timeout=10)
    m = metrics.json() if metrics.status_code == 200 else {}
    check("3::remote-real-telemetry", metrics.status_code == 200 and len(m) >= 3,
          f"keys={sorted(m)[:6]}")

    procs = httpx.get(HOST_LAN_URL + "/api/system/processes", headers=dev, timeout=10)
    check("3::remote-process-list", procs.status_code == 200 and len(procs.json()) > 0,
          f"{len(procs.json())} processes")

    # REAL remote process control: spawn a victim, kill it through the API,
    # then verify it actually died.
    victim = subprocess.Popen(["sleep", "300"])
    time.sleep(0.4)
    kill = httpx.post(HOST_LAN_URL + "/api/system/processes/kill",
                      json={"pid": victim.pid}, headers=dev, timeout=10)
    time.sleep(0.6)
    dead = victim.poll() is not None
    check("3::remote-process-kill", kill.status_code == 200 and dead,
          f"pid={victim.pid} HTTP {kill.status_code} alive={not dead}")

    # REAL remote vault operations, verified on disk afterwards.
    ops = httpx.post(HOST_LAN_URL + "/api/files/ops",
                     json={"action": "mkdir", "path": "e2e-dir"}, headers=dev, timeout=5)
    check("3::remote-vault-mkdir", ops.status_code == 200 and (VAULT_DIR / "e2e-dir").is_dir(),
          f"HTTP {ops.status_code}")
    listing = httpx.get(HOST_LAN_URL + "/api/files/list", params={"path": "e2e-dir"},
                        headers=dev, timeout=5)
    check("3::remote-vault-list", listing.status_code == 200, f"HTTP {listing.status_code}")
    ops = httpx.post(HOST_LAN_URL + "/api/files/ops",
                     json={"action": "rename", "path": "e2e-dir", "destination": "e2e-renamed"},
                     headers=dev, timeout=5)
    check("3::remote-vault-rename", ops.status_code == 200 and (VAULT_DIR / "e2e-renamed").is_dir(),
          f"HTTP {ops.status_code}")
    ops = httpx.post(HOST_LAN_URL + "/api/files/ops",
                     json={"action": "delete", "path": "e2e-renamed"}, headers=dev, timeout=5)
    check("3::remote-vault-delete", ops.status_code == 200
          and not (VAULT_DIR / "e2e-renamed").exists(), f"HTTP {ops.status_code}")

    # Path traversal must be refused, not performed.
    traversal = httpx.post(HOST_LAN_URL + "/api/files/ops",
                           json={"action": "mkdir", "path": "../escaped"}, headers=dev, timeout=5)
    escaped = (E2E_ROOT / "escaped").exists()
    check("3::traversal-refused", traversal.status_code in (400, 403) and not escaped,
          f"HTTP {traversal.status_code} escaped={escaped}")

    return device_id, device_token


# ---------------------------------------------------------------------------
# Phase 4 — least privilege + revocation kills live sessions
# ---------------------------------------------------------------------------

def phase4(main_device_id: str, main_token: str) -> None:
    print("\n=== PHASE 4 — least privilege and revocation ===")
    ipc = {"Authorization": f"Bearer {LOCAL_IPC_SECRET}"}

    code = httpx.post(HOST_LAN_URL + "/api/devices/pair/code", headers=ipc,
                      timeout=5).json()["code"]
    claim = httpx.post(HOST_LAN_URL + "/api/devices/pair/claim",
                       json={"pairing_code": code, "name": "e2e-viewer",
                             "device_type": "tablet"}, timeout=5).json()
    viewer_id, viewer_token = claim["device_id"], claim["access_token"]
    httpx.post(f"{HOST_LAN_URL}/api/devices/{viewer_id}/approve",
               json={"profile": "VIEWER"}, headers=ipc, timeout=5)

    r = httpx.post(HOST_LAN_URL + "/api/system/processes/kill", json={"pid": 424242},
                   headers={"Authorization": f"Bearer {viewer_token}"}, timeout=5)
    check("4::viewer-cannot-kill", r.status_code == 403, f"HTTP {r.status_code}")
    r = httpx.post(HOST_LAN_URL + "/api/files/ops", json={"action": "mkdir", "path": "nope"},
                   headers={"Authorization": f"Bearer {viewer_token}"}, timeout=5)
    check("4::viewer-cannot-write-vault", r.status_code == 403
          and not (VAULT_DIR / "nope").exists(), f"HTTP {r.status_code}")
    r = httpx.get(HOST_LAN_URL + "/api/audit",
                  headers={"Authorization": f"Bearer {viewer_token}"}, timeout=5)
    check("4::viewer-cannot-read-audit", r.status_code == 403, f"HTTP {r.status_code}")

    r = httpx.post(f"{HOST_LAN_URL}/api/devices/{viewer_id}/revoke", headers=ipc, timeout=5)
    check("4::viewer-revoked", r.status_code == 200, f"HTTP {r.status_code}")
    r = httpx.get(HOST_LAN_URL + "/api/devices",
                  headers={"Authorization": f"Bearer {viewer_token}"}, timeout=5)
    check("4::revoked-token-dead", r.status_code == 401, f"HTTP {r.status_code}")

    # Revocation kills the MAIN device's live session immediately.
    started = httpx.post(HOST_LAN_URL + "/api/sessions/start",
                         json={"device_id": main_device_id, "token": main_token},
                         timeout=5).json()
    check("4::main-session-active", "session_token" in started,
          "session reopened for the revocation test")
    r = httpx.post(f"{HOST_LAN_URL}/api/devices/{main_device_id}/revoke",
                   headers=ipc, timeout=5)
    check("4::main-revoked", r.status_code == 200, f"HTTP {r.status_code}")
    live = httpx.get(HOST_LAN_URL + "/api/sessions", headers=ipc, timeout=5).json()
    check("4::sessions-empty-after-revoke", len(live) == 0, f"{len(live)} live session(s)")
    r = httpx.get(HOST_LAN_URL + "/api/system/metrics",
                  headers={"Authorization": f"Bearer {main_token}"}, timeout=5)
    check("4::main-device-token-dead", r.status_code == 401, f"HTTP {r.status_code}")

    # Re-approval of a revoked device must be impossible (state machine).
    r = httpx.post(f"{HOST_LAN_URL}/api/devices/{main_device_id}/approve",
                   json={"profile": "ADMIN"}, headers=ipc, timeout=5)
    check("4::revoked-cannot-return", r.status_code == 409, f"HTTP {r.status_code}")


# ---------------------------------------------------------------------------
# Phase 5 — audit hash-chain integrity (verify + live tamper detection)
# ---------------------------------------------------------------------------

def audit_file() -> Path:
    candidates = sorted(DATA_DIR.glob("*audit*.jsonl")) or sorted(DATA_DIR.glob("*audit*"))
    if not candidates:
        raise SystemExit(f"no audit file found in {DATA_DIR}: {sorted(DATA_DIR.iterdir())}")
    return candidates[-1]


def phase5() -> None:
    print("\n=== PHASE 5 — audit hash-chain integrity ===")
    ipc = {"Authorization": f"Bearer {LOCAL_IPC_SECRET}"}
    r = httpx.get(HOST_LAN_URL + "/api/audit/verify", headers=ipc, timeout=10).json()
    check("5::chain-valid-before-tamper", r.get("valid") is True, f"resp={r}")

    path = audit_file()
    original = path.read_bytes()
    path.write_bytes(original + b'{"tampered": true}\n')
    r = httpx.get(HOST_LAN_URL + "/api/audit/verify", headers=ipc, timeout=10).json()
    check("5::tamper-detected", r.get("valid") is False, f"resp={r}")

    path.write_bytes(original)  # restore the exact bytes
    r = httpx.get(HOST_LAN_URL + "/api/audit/verify", headers=ipc, timeout=10).json()
    check("5::chain-valid-after-restore", r.get("valid") is True, f"resp={r}")

    entries = httpx.get(HOST_LAN_URL + "/api/audit", params={"limit": 100}, headers=ipc,
                        timeout=10).json()
    denied = [e for e in entries if e.get("result") == "denied"]
    check("5::denials-audited", len(denied) >= 3, f"{len(denied)} denied events in the chain")


# ---------------------------------------------------------------------------
# Phase 6 — emergency stop through the operator console
# ---------------------------------------------------------------------------

def phase6(console_cookie: str) -> None:
    print("\n=== PHASE 6 — emergency stop (console -> host, verified) ===")
    ipc = {"Authorization": f"Bearer {LOCAL_IPC_SECRET}"}

    if not console_cookie:
        skip("6::console-emergency-stop", "console-plane credentials unavailable")
        return

    # A live approved device with an ACTIVE session must exist so the kill
    # switch demonstrably terminates real work (not a zero-argument claim).
    code = httpx.post(HOST_LAN_URL + "/api/devices/pair/code", headers=ipc,
                      timeout=5).json()["code"]
    claim = httpx.post(HOST_LAN_URL + "/api/devices/pair/claim",
                       json={"pairing_code": code, "name": "e2e-victim",
                             "device_type": "phone"}, timeout=5).json()
    victim_id, victim_token = claim["device_id"], claim["access_token"]
    httpx.post(f"{HOST_LAN_URL}/api/devices/{victim_id}/approve",
               json={"profile": "OPERATOR"}, headers=ipc, timeout=5)
    session = httpx.post(HOST_LAN_URL + "/api/sessions/start",
                         json={"device_id": victim_id, "token": victim_token},
                         timeout=5).json()
    check("6::live-session-before-stop", "session_token" in session,
          f"session={str(session.get('session_id', ''))[:8]}…")

    s = httpx.Client(base_url=CONSOLE_URL, timeout=25, headers={"Cookie": console_cookie})
    stop = s.post("/api/security/emergency-stop", json={})
    body = stop.json() if stop.status_code == 200 else {}
    host_payload = body.get("host") if isinstance(body.get("host"), dict) else {}
    check("6::kill-switch-acknowledged", stop.status_code == 200 and body.get("ok") is True
          and host_payload.get("stopped_sessions", 0) >= 1,
          f"HTTP {stop.status_code} stopped_sessions={host_payload.get('stopped_sessions')}")

    live = httpx.get(HOST_LAN_URL + "/api/sessions", headers=ipc, timeout=5).json()
    check("6::host-sessions-terminated", len(live) == 0, f"{len(live)} live session(s) remain")

    # The victim's credential is still valid (the kill switch does not
    # delete devices), so a 503 here isolates the reconnect LOCKOUT itself.
    blocked = httpx.post(HOST_LAN_URL + "/api/sessions/start",
                         json={"device_id": victim_id, "token": victim_token}, timeout=5)
    check("6::reconnect-lockout-active", blocked.status_code == 503, f"HTTP {blocked.status_code}")

    r = httpx.get(HOST_LAN_URL + "/api/audit/verify", headers=ipc, timeout=10).json()
    check("6::audit-chain-intact-after-stop", r.get("valid") is True, f"resp={r}")
    s.close()


# ---------------------------------------------------------------------------

def main() -> None:
    print("TEKA EYE — E2E verification on a live virtual system")
    print(f"  host LAN : {HOST_LAN_URL}")
    print(f"  host loop: {HOST_LOOP_URL}")
    print(f"  console  : {CONSOLE_URL}")
    print(f"  test root: {E2E_ROOT}")

    shutil.rmtree(E2E_ROOT, ignore_errors=True)
    for d in (DATA_DIR, LOG_DIR, VAULT_DIR):
        d.mkdir(parents=True, exist_ok=True)

    host = boot_host()
    main_device_id = main_token = console_cookie = ""
    try:
        phase0()
        phase1()
        console_cookie = phase2()
        main_device_id, main_token = phase3()
        phase4(main_device_id, main_token)
        phase5()
        phase6(console_cookie)
    finally:
        host.terminate()
        try:
            host.wait(timeout=10)
        except subprocess.TimeoutExpired:
            host.kill()

    print("\n=== SUMMARY ===")
    passed = sum(1 for _, st in RESULTS if st == "PASS")
    skipped = sum(1 for _, st in RESULTS if st == "SKIP")
    print(f"  {passed} passed, {skipped} skipped, {len(RESULTS)} total checks")
    if skipped == 0 and passed == len(RESULTS):
        print("  Remote control of the virtual system: VERIFIED end-to-end.")


if __name__ == "__main__":
    main()
