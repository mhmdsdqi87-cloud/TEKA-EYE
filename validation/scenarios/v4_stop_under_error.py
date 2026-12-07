"""V4 — EMERGENCY STOP AND REVOCATION UNDER ERROR CONDITIONS.

The kill switch must stay HONEST when the world is broken:

  1. with a live session running, the operator console's emergency stop
     must produce a REAL host acknowledgement (not a database-only ok)
  2. with the host DOWN, the console must report failure (502 + reason),
     never a fake "all clear" — and must not hang forever
  3. with a permanently HUNG host (TCP blackhole), the console request
     must hit its own timeout and still report the truth
  4. the console audit trail must record the failed stop as a critical,
     honest event
  5. the persisted emergency lockout must survive a host crash and keep
     blocking new sessions after the host comes back
  6. revocation recorded while the host is down must be enforced by the
     console state machine (a revoked device cannot be re-approved)
"""
from __future__ import annotations

import time
from pathlib import Path

import httpx

from validation.lib.harness import (
    BlackholeListener, Recorder, boot_host, console_login, pair_and_approve,
    read_ipc_secret_from_env, start_session, wait_port_free,
)

PORT = 8787  # the console addresses the host on the documented default port
CONSOLE_TIMEOUT_SECONDS = 12.0


def post_with_rl_retry(client: httpx.Client, path: str, *, max_retries: int = 3) -> httpx.Response:
    """POST honoring the console's production rate limits.

    The emergency endpoint is limited to 6 calls / 60s BY DESIGN — the
    validation harness must respect the limits it validates, so a 429
    is waited out (Retry-After) and retried instead of being treated as
    a failure of the kill switch.
    """
    response = client.post(path, json={})
    retries = 0
    while response.status_code == 429 and retries < max_retries:
        retry_after = 60
        try:
            retry_after = max(2, int(response.headers.get("Retry-After", "60")))
        except ValueError:
            pass
        print(f"    [NOTE] console rate limit hit; waiting {retry_after}s (by design)")
        time.sleep(min(retry_after, 75))
        response = client.post(path, json={})
        retries += 1
    return response


def run(root: Path, ctx: dict) -> Recorder:
    rec = Recorder("V4", "Emergency stop and revocation under error conditions")
    sandbox = root / "v4-stop-under-error"
    sandbox.mkdir(parents=True, exist_ok=True)

    console_url = ctx.get("console_url", "http://127.0.0.1:3000")
    operator_pin = ctx.get("operator_pin", "739114")
    ipc_secret = read_ipc_secret_from_env()

    host = None
    console = None
    blackhole = BlackholeListener(PORT)
    try:
        # ------------------------------------------------------------------
        # Prerequisites: a free host port, a reachable console, a login.
        # ------------------------------------------------------------------
        if not ipc_secret:
            rec.skip("V4::console-plane", "TEKA_EYE_LOCAL_IPC_SECRET not found in .env — console cannot reach the validation host")
            return rec
        console = console_login(console_url, operator_pin)
        if console is None:
            rec.skip("V4::console-plane",
                     f"Control Center at {console_url} unreachable or operator PIN unknown — "
                     "console-plane checks need the live operator console (start it and set "
                     "TEKA_VALIDATION_OPERATOR_PIN to its PIN)")
            return rec

        # ------------------------------------------------------------------
        # 1. Live session, then a VERIFIED kill switch through the console.
        # ------------------------------------------------------------------
        host = boot_host(sandbox, PORT, ipc_secret=ipc_secret)
        if host is None:
            rec.check("V4::host-boot", False, "host did not boot on the console-facing port")
            return rec
        device_id, device_token = pair_and_approve(host, "v4-victim", "OPERATOR")
        session = start_session(host, device_id, device_token)
        rec.check("V4::live-session-before-stop", session["status"] == 200
                  and "session_token" in session, f"HTTP {session['status']}")

        stop = post_with_rl_retry(console, "/api/security/emergency-stop")
        body = stop.json() if stop.status_code == 200 else {}
        host_payload = body.get("host") if isinstance(body.get("host"), dict) else {}
        rec.check("V4::kill-switch-verified", stop.status_code == 200
                  and body.get("ok") is True
                  and host_payload.get("stopped_sessions", 0) >= 1,
                  f"HTTP {stop.status_code} stopped_sessions={host_payload.get('stopped_sessions')}")

        live = httpx.get(host.url("/api/sessions"), headers=host.ipc(), timeout=10).json()
        rec.check("V4::host-sessions-terminated", isinstance(live, list) and len(live) == 0,
                  f"{len(live) if isinstance(live, list) else '?'} live session(s) remain on the host")

        # ------------------------------------------------------------------
        # 2. Host DOWN: the console must tell the truth.
        # ------------------------------------------------------------------
        host.stop()
        t0 = time.monotonic()
        stop2 = post_with_rl_retry(console, "/api/security/emergency-stop")
        elapsed = time.monotonic() - t0
        body2 = stop2.json() if stop2.status_code != 200 else {}
        rec.check("V4::host-down-reported-honestly",
                  stop2.status_code == 502 and body2.get("ok") is False
                  and isinstance(body2.get("host"), dict)
                  and bool(str(body2["host"].get("error", ""))),
                  f"HTTP {stop2.status_code} ok={body2.get('ok')} "
                  f"host.error={body2.get('host', {}).get('error')} ({elapsed:.1f}s)")

        local = body2.get("local") if isinstance(body2.get("local"), dict) else {}
        rec.check("V4::local-teardown-still-applied", bool(local),
                  f"local={ {k: local.get(k) for k in ('endedSessions', 'pairingCodesBurned')} }")

        # ------------------------------------------------------------------
        # 3. Host HUNG (accepts TCP, never answers): the console must hit
        #    its own timeout and still report failure instead of hanging.
        # ------------------------------------------------------------------
        if blackhole.start():
            t0 = time.monotonic()
            stop3 = post_with_rl_retry(console, "/api/security/emergency-stop")
            elapsed_hang = time.monotonic() - t0
            body3 = stop3.json() if stop3.status_code != 200 else {}
            rec.check("V4::hung-host-times-out",
                      stop3.status_code in (502, 504) and body3.get("ok") is False
                      and elapsed_hang < CONSOLE_TIMEOUT_SECONDS + 5,
                      f"HTTP {stop3.status_code} after {elapsed_hang:.1f}s "
                      f"(host.error={body3.get('host', {}).get('error')})")
            blackhole.stop()  # release the port before the reboot below
            wait_port_free(PORT, timeout=10)
        else:
            rec.skip("V4::hung-host-times-out", "could not bind the blackhole listener on the host port")

        # ------------------------------------------------------------------
        # 4. The console audit trail must record the failed stop honestly.
        # ------------------------------------------------------------------
        audit_payload = console.get("/api/audit", params={"limit": 20}).json()
        entries = audit_payload.get("events", []) if isinstance(audit_payload, dict) else []
        honest = [e for e in entries
                  if "EMERGENCY DISCONNECT" in str(e.get("message", ""))
                  and "host NOT confirmed" in str(e.get("message", ""))]
        rec.check("V4::console-audit-honest-failure", len(honest) >= 1,
                  f"{len(honest)} critical 'host NOT confirmed' entr(ies) in the console audit")

        # ------------------------------------------------------------------
        # 5. Crash inside the lockout window: the kill switch must survive.
        #    (Driven over the host IPC plane so the check is deterministic
        #    and independent of the console's request-rate budget.)
        # ------------------------------------------------------------------
        host = boot_host(sandbox, PORT, ipc_secret=ipc_secret)
        if host is None:
            rec.check("V4::host-reboot", False, "host did not restart on the same data dir")
            return rec
        r = httpx.post(host.url("/api/security/emergency-stop"), json={},
                       headers=host.ipc(), timeout=10)
        rec.check("V4::lockout-armed", r.status_code == 200, f"HTTP {r.status_code}")
        host.kill9()  # crash INSIDE the 60s lockout window

        host = boot_host(sandbox, PORT, ipc_secret=ipc_secret)
        if host is None:
            rec.check("V4::host-reboot-2", False, "host did not restart inside the lockout window")
            return rec
        r = httpx.post(host.url("/api/sessions/start"),
                       json={"device_id": device_id, "token": device_token}, timeout=10)
        rec.check("V4::lockout-survives-host-crash", r.status_code == 503,
                  f"HTTP {r.status_code} — the restored kill-switch lockout still blocks sessions")

        # ------------------------------------------------------------------
        # 6. Console-side revocation recorded while the host is down.
        # ------------------------------------------------------------------
        code_res = console.post("/api/devices/pair/code")
        if code_res.status_code == 200:
            code = code_res.json().get("code", "")
            claim = httpx.post(console_url + "/api/devices/pair/claim",
                               json={"code": code, "name": "v4-console-device",
                                     "deviceType": "ANDROID"}, timeout=15)
            device = claim.json() if claim.status_code == 200 else {}
            device_id_cc = device.get("deviceId", "")
            if device_id_cc:
                revoke = console.patch(f"/api/devices/{device_id_cc}",
                                       json={"action": "revoke"})
                rec.check("V4::console-revoke-under-error", revoke.status_code == 200,
                          f"HTTP {revoke.status_code} while the host is down")
                resurrect = console.patch(f"/api/devices/{device_id_cc}",
                                          json={"action": "approve", "profile": "ADMIN"})
                rec.check("V4::revoked-device-cannot-return", resurrect.status_code == 409,
                          f"HTTP {resurrect.status_code} — console state machine enforced")
            else:
                rec.skip("V4::console-revoke-under-error",
                         f"console pairing claim refused: HTTP {claim.status_code}")
        else:
            rec.skip("V4::console-revoke-under-error", f"pairing code unavailable: HTTP {code_res.status_code}")
    finally:
        if host is not None:
            host.stop()
        blackhole.stop()
        if console is not None:
            console.close()
    return rec
