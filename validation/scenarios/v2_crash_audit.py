"""V2 — AUDIT INTEGRITY AFTER SUDDEN TERMINATION.

The audit trail must stay trustworthy across the ugliest failure modes:

  1. SIGKILL while audit events are being written: the chain must
     verify as valid afterwards (a crash alone never corrupts it).
  2. A power-loss style truncated tail (bytes cut mid-line at file
     level): boot repair must remove the never-committed partial line,
     announce it, and the chain must keep verifying as new entries are
     appended — previously a truncated tail poisoned the file forever.
  3. Injected tampered content must STILL break verification (repair
     must never become a tamper-laundering tool).
  4. A failed audit write (unwritable sink) must be loud: counted,
     surfaced by /api/audit/verify, and never crash the host.
"""
from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path

import httpx

from validation.lib.harness import (
    HostProcess, Recorder, boot_host, pair_and_approve, start_session, verify_chain,
)

PORT = 8792
BURST_SECONDS = 6.0  # audited-denial traffic before the crash


def _fire_denial_burst(host: HostProcess, stop: threading.Event, counter: list) -> None:
    """Fire unauthenticated requests, each of which writes an audited denial."""
    while not stop.is_set():
        try:
            httpx.get(host.url("/api/system/metrics"), timeout=5)
            counter[0] += 1
        except httpx.HTTPError:
            pass
        time.sleep(0.05)  # ~20/s, well under the 120-per-10s limiter


def _audit_path(sandbox: Path) -> Path:
    return sandbox / "data" / "audit.log"


def run(root: Path, ctx: dict) -> Recorder:
    rec = Recorder("V2", "Audit integrity after sudden termination (crash, power loss, tamper, sink failure)")
    sandbox = root / "v2-crash-audit"
    sandbox.mkdir(parents=True, exist_ok=True)
    audit_file = _audit_path(sandbox)

    host: HostProcess | None = None
    try:
        # ------------------------------------------------------------------
        # 1. SIGKILL mid-write, then verify the chain on the next boot.
        # ------------------------------------------------------------------
        host = boot_host(sandbox, PORT)
        if host is None:
            rec.check("V2::boot", False, "host did not boot")
            return rec

        stop = threading.Event()
        counter = [0]
        burst = threading.Thread(target=_fire_denial_burst, args=(host, stop, counter), daemon=True)
        burst.start()
        time.sleep(BURST_SECONDS)  # the audit file is being appended to right now
        killed = host.kill9()
        stop.set()
        burst.join(timeout=5)
        lines_before = len(audit_file.read_text(encoding="utf-8").splitlines()) if audit_file.exists() else 0
        rec.check("V2::crash-mid-write", killed and counter[0] > 20,
                  f"{counter[0]} audited requests in flight, SIGKILL delivered, "
                  f"{lines_before} chain line(s) on disk")

        host = boot_host(sandbox, PORT)
        if host is None:
            rec.check("V2::boot-after-crash", False, "host did not restart")
            return rec
        chain = verify_chain(host)
        rec.check("V2::crash-does-not-corrupt-chain", chain.get("valid") is True
                  and chain.get("incomplete_tail", 0) <= 1,
                  f"valid={chain.get('valid')} checked={chain.get('checked')} "
                  f"incomplete_tail={chain.get('incomplete_tail')}")

        # New entries on the recovered chain.
        httpx.get(host.url("/api/system/metrics"), timeout=10)
        chain2 = verify_chain(host)
        rec.check("V2::chain-accepts-new-entries", chain2.get("valid") is True
                  and chain2.get("checked", 0) > chain.get("checked", 0),
                  f"checked={chain2.get('checked')}")

        # ------------------------------------------------------------------
        # 2. Power-loss simulation: truncate the file mid-last-line while
        #    the host is DOWN, then boot. Boot repair must fix it and the
        #    chain must keep verifying as entries are appended afterwards.
        # ------------------------------------------------------------------
        host.stop()
        good_bytes = audit_file.read_bytes()
        audit_file.write_bytes(good_bytes[:-25])  # cut 25 bytes: unterminated partial JSON
        rec.note("power-loss simulated: last audit line truncated mid-write at file level")

        host = boot_host(sandbox, PORT)
        if host is None:
            rec.check("V2::boot-after-power-loss", False, "host did not restart")
            return rec
        chain3 = verify_chain(host)
        rec.check("V2::truncated-tail-repaired", chain3.get("valid") is True,
                  f"valid={chain3.get('valid')} incomplete_tail={chain3.get('incomplete_tail')}")

        httpx.get(host.url("/api/system/metrics"), timeout=10)
        httpx.get(host.url("/api/system/metrics"), timeout=10)
        chain4 = verify_chain(host)
        rec.check("V2::append-after-repair-keeps-chain-valid", chain4.get("valid") is True
                  and chain4.get("checked", 0) > chain3.get("checked", 0),
                  f"checked={chain4.get('checked')} — the truncated tail no longer poisons the file")

        # ------------------------------------------------------------------
        # 3. Tamper detection must stay strict after all that repair work.
        # ------------------------------------------------------------------
        host.stop()
        lines = audit_file.read_text(encoding="utf-8").splitlines()
        if len(lines) > 3:
            lines.insert(3, '{"evil": "injected"}')
            audit_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
            host = boot_host(sandbox, PORT)
            if host is not None:
                chain5 = verify_chain(host)
                rec.check("V2::tamper-still-detected", chain5.get("valid") is False,
                          f"valid={chain5.get('valid')} — injected content still breaks the chain")
                host.stop()
                # Restore and prove a clean boot verifies again.
                audit_file.write_text("\n".join(lines[:3] + lines[4:]) + "\n", encoding="utf-8")
            else:
                rec.check("V2::tamper-still-detected", False, "host failed to boot for the tamper check")
        else:
            rec.skip("V2::tamper-still-detected", "not enough chain lines to inject mid-file")

        host = boot_host(sandbox, PORT)
        if host is None:
            rec.check("V2::boot-after-restore", False, "host did not restart")
            return rec
        chain6 = verify_chain(host)
        rec.check("V2::clean-after-restore", chain6.get("valid") is True,
                  f"valid={chain6.get('valid')}")

        # ------------------------------------------------------------------
        # 4. Failed audit write must be loud (swapped sink: the log path
        #    becomes a DIRECTORY, so every append fails — works as any user,
        #    unlike permission bits which root ignores).
        # ------------------------------------------------------------------
        backup = audit_file.with_suffix(".log.bak")
        shutil.move(str(audit_file), str(backup))
        audit_file.mkdir()  # writes to the audit path now fail with IsADirectoryError
        try:
            r = httpx.get(host.url("/api/host"), headers=host.ipc(), timeout=10)
            host_alive = r.status_code == 200
            # Force audit WRITES against the broken sink: unauthenticated
            # requests produce an audited AUTH denial on every attempt.
            for _ in range(3):
                try:
                    httpx.get(host.url("/api/system/metrics"), timeout=10)
                except httpx.HTTPError:
                    pass
            time.sleep(0.3)
            verify_during_failure = verify_chain(host)
            rec.check("V2::failed-write-never-crashes-host", host_alive,
                      f"GET /api/host -> HTTP {r.status_code} with the audit sink broken")
            rec.check("V2::failed-write-never-silent",
                      verify_during_failure.get("dropped_writes", 0) >= 1
                      and verify_during_failure.get("valid") is False,
                      f"dropped_writes={verify_during_failure.get('dropped_writes')} "
                      f"valid={verify_during_failure.get('valid')} — the failure is surfaced, not hidden")
        finally:
            # Restore the real log file before the next boot.
            audit_file.rmdir()
            shutil.move(str(backup), str(audit_file))

        # A fresh process must verify clean again.
        host.stop()
        host = boot_host(sandbox, PORT)
        if host is not None:
            chain7 = verify_chain(host)
            rec.check("V2::recovered-after-sink-failure", chain7.get("valid") is True,
                      f"valid={chain7.get('valid')} checked={chain7.get('checked')}")
        else:
            rec.check("V2::recovered-after-sink-failure", False, "host did not restart")
    finally:
        if host is not None:
            host.stop()
    return rec
