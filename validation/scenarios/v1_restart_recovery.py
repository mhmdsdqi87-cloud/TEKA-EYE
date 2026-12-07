"""V1 — HOST RESTART RECOVERY.

The host is killed with SIGKILL (no cleanup, no shutdown hooks — the
'honest crash') and restarted against the SAME data directory. Every
piece of security state must come back exactly as it was left:

  1. the device registry survives the crash (hashes, statuses, profiles)
  2. approved device credentials keep working after the restart
  3. in-memory sessions are gone (no session ghosts)
  4. the audit hash chain survives and CONTINUES cleanly on the same file
  5. revocation survives the restart and a revoked device can never
     be resurrected through approval
  6. the emergency lockout is persisted — restarting the host must not
     act as an undo button for the kill switch
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

from validation.lib.harness import (
    HostProcess, Recorder, boot_host, pair_and_approve, start_session, verify_chain,
)

PORT = 8791


def run(root: Path, ctx: dict) -> Recorder:
    rec = Recorder("V1", "Restart recovery — the host must come back exactly as it left")
    sandbox = root / "v1-restart"
    sandbox.mkdir(parents=True, exist_ok=True)

    host: HostProcess | None = None
    try:
        # ------------------------------------------------------------------
        # First life: create real state (devices, session, audit entries).
        # ------------------------------------------------------------------
        host = boot_host(sandbox, PORT)
        if host is None:
            rec.check("V1::first-boot", False, "host did not boot")
            return rec
        rec.check("V1::first-boot", True, f"api up on {host.base_url}")

        device_id, device_token = pair_and_approve(host, "v1-survivor", "OPERATOR")
        viewer_id, viewer_token = pair_and_approve(host, "v1-revoked", "VIEWER")
        rec.check("V1::state-created", bool(device_id and viewer_id),
                  f"survivor={device_id[:12]}… revoked-candidate={viewer_id[:12]}…")

        session = start_session(host, device_id, device_token)
        rec.check("V1::session-active-before-crash", session["status"] == 200
                  and "session_token" in session, f"HTTP {session['status']}")

        chain = verify_chain(host)
        rec.check("V1::chain-valid-before-crash", chain.get("valid") is True,
                  f"checked={chain.get('checked')}")

        # ------------------------------------------------------------------
        # SIGKILL — the crash. Then verify what survived on disk.
        # ------------------------------------------------------------------
        killed = host.kill9()
        rec.check("V1::crash-simulated", killed, "SIGKILL delivered and reaped")

        registry_path = sandbox / "data" / "devices.json"
        try:
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
            survivors = {d["device_id"]: d for d in registry}
            survivor_ok = (
                survivors.get(device_id, {}).get("status") == "APPROVED"
                and len(survivors.get(device_id, {}).get("token_hash", "")) == 64
                and survivors.get(viewer_id, {}).get("status") == "APPROVED"
            )
        except (OSError, ValueError, KeyError):
            survivor_ok = False
        rec.check("V1::registry-survives-crash", survivor_ok,
                  f"{len(registry) if 'registry' in dir() else 0} device record(s) intact on disk")

        # ------------------------------------------------------------------
        # Second life: everything must come back.
        # ------------------------------------------------------------------
        host = boot_host(sandbox, PORT)
        if host is None:
            rec.check("V1::restart-boot", False, "host did not restart on the same data dir")
            return rec
        rec.check("V1::restart-boot", True, "host restarted on the same data directory")

        r = httpx.get(host.url("/api/system/metrics"),
                      headers={"Authorization": f"Bearer {device_token}"}, timeout=10)
        rec.check("V1::credential-survives-restart", r.status_code == 200,
                  f"HTTP {r.status_code} with the pre-crash device token")

        live = httpx.get(host.url("/api/sessions"), headers=host.ipc(), timeout=10).json()
        rec.check("V1::sessions-cleared-after-crash", isinstance(live, list) and len(live) == 0,
                  f"{len(live) if isinstance(live, list) else '?'} live session(s) (memory-only, no ghosts)")

        chain2 = verify_chain(host)
        rec.check("V1::chain-survives-restart", chain2.get("valid") is True
                  and chain2.get("checked", 0) >= chain.get("checked", 0),
                  f"checked={chain2.get('checked')} (pre-crash: {chain.get('checked')})")

        # The recovered chain must accept NEW entries without any repair.
        httpx.get(host.url("/api/system/metrics"), timeout=10)  # unauthenticated -> audited denial
        chain3 = verify_chain(host)
        rec.check("V1::chain-continues-after-restart", chain3.get("valid") is True
                  and chain3.get("checked", 0) > chain2.get("checked", 0),
                  f"new denial audited; checked={chain3.get('checked')}")

        # ------------------------------------------------------------------
        # Third life: revocation must survive a crash too.
        # ------------------------------------------------------------------
        r = httpx.post(f"{host.url('/api/devices')}/{viewer_id}/revoke",
                       headers=host.ipc(), timeout=10)
        rec.check("V1::viewer-revoked", r.status_code == 200, f"HTTP {r.status_code}")
        host.kill9()

        host = boot_host(sandbox, PORT)
        if host is None:
            rec.check("V1::third-boot", False, "host did not restart after revocation")
            return rec
        r = httpx.get(host.url("/api/system/metrics"),
                      headers={"Authorization": f"Bearer {viewer_token}"}, timeout=10)
        rec.check("V1::revocation-survives-restart", r.status_code == 401,
                  f"HTTP {r.status_code} with the revoked device token")
        r = httpx.post(f"{host.url('/api/devices')}/{viewer_id}/approve",
                       json={"profile": "ADMIN"}, headers=host.ipc(), timeout=10)
        rec.check("V1::revoked-cannot-resurrect", r.status_code == 409,
                  f"HTTP {r.status_code} (state machine enforced across restarts)")

        # ------------------------------------------------------------------
        # Fourth life: the emergency lockout survives a crash.
        # ------------------------------------------------------------------
        r = httpx.post(host.url("/api/security/emergency-stop"), json={}, headers=host.ipc(), timeout=10)
        stop_ok = r.status_code == 200
        lockout_file = sandbox / "data" / "lockout.json"
        rec.check("V1::kill-switch-fires", stop_ok, f"HTTP {r.status_code}")
        rec.check("V1::lockout-persisted-to-disk", lockout_file.exists(),
                  "lockout deadline written to the data directory")
        host.kill9()  # crash INSIDE the lockout window

        host = boot_host(sandbox, PORT)
        if host is None:
            rec.check("V1::fourth-boot", False, "host did not restart inside the lockout window")
            return rec
        r = httpx.post(host.url("/api/sessions/start"),
                       json={"device_id": device_id, "token": device_token}, timeout=10)
        rec.check("V1::lockout-survives-restart", r.status_code == 503,
                  f"HTTP {r.status_code} — restart cannot undo the kill switch")
    finally:
        if host is not None:
            host.stop()
    return rec
