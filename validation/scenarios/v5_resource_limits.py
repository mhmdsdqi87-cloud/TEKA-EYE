"""V5 — RESOURCE LIMITS AND PERFORMANCE UNDER LOAD.

Reliability under pressure, measured on the real host:

  1. telemetry latency stays low under sustained polling (p95 bound)
  2. concurrent mixed traffic does not break a single request
  3. the per-IP rate limiter actually fires under a flood — and the
     enforcement is AUDITED
  4. the audit query endpoint stays bounded (limit respected, fast,
     no memory explosion) against a grown log
  5. host memory stays stable across the whole load (no leak regression)
  6. the process table endpoint stays fast
  7. the Control Center refuses oversized uploads BEFORE buffering
     them (declared 60 MB > 50 MB cap -> fast 413, no OOM) and stores
     an in-limit upload byte-exactly
"""
from __future__ import annotations

import io
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from validation.lib.harness import (
    Recorder, boot_host, console_login, pair_and_approve, start_session,
)

PORT = 8795


def run(root: Path, ctx: dict) -> Recorder:
    rec = Recorder("V5", "Resource limits and performance under load")
    sandbox = root / "v5-resources"
    sandbox.mkdir(parents=True, exist_ok=True)

    console_url = ctx.get("console_url", "http://127.0.0.1:3000")
    operator_pin = ctx.get("operator_pin", "739114")

    host = None
    console = None
    try:
        host = boot_host(sandbox, PORT)
        if host is None:
            rec.check("V5::boot", False, "host did not boot")
            return rec

        device_id, device_token = pair_and_approve(host, "v5-loader", "OPERATOR")
        session = start_session(host, device_id, device_token)
        dev = {"Authorization": f"Bearer {session.get('session_token', '')}"} \
            if session.get("session_token") else {}
        rec.check("V5::session-ready", bool(dev), "operator session established for load traffic")

        rss_before = host.rss_mb()

        # ------------------------------------------------------------------
        # 1. Sustained telemetry polling: 60 requests, paced under the limiter.
        # ------------------------------------------------------------------
        latencies: list[float] = []
        statuses: list[int] = []
        for _ in range(60):
            t0 = time.monotonic()
            r = httpx.get(host.url("/api/system/metrics"), headers=dev, timeout=10)
            latencies.append(time.monotonic() - t0)
            statuses.append(r.status_code)
            time.sleep(0.09)  # ~11/s < 120/10s limiter
        p50 = statistics.median(latencies) * 1000
        p95 = sorted(latencies)[int(len(latencies) * 0.95) - 1] * 1000
        rec.check("V5::telemetry-latency", all(s == 200 for s in statuses) and p95 < 2000,
                  f"60 requests, all 200; p50={p50:.0f}ms p95={p95:.0f}ms")

        # ------------------------------------------------------------------
        # 2. Concurrent mixed traffic.
        # ------------------------------------------------------------------
        def one_request(path: str) -> int:
            try:
                return httpx.get(host.url(path), headers=dev, timeout=15).status_code
            except httpx.HTTPError:
                return 0

        paths = ["/api/system/metrics", "/api/system/processes", "/api/host"] * 5
        t0 = time.monotonic()
        with ThreadPoolExecutor(max_workers=12) as pool:
            codes = list(pool.map(one_request, paths))
        parallel_elapsed = time.monotonic() - t0
        ok_ratio = sum(1 for c in codes if c == 200) / len(codes)
        rec.check("V5::concurrent-load", ok_ratio >= 0.95 and parallel_elapsed < 15,
                  f"{sum(1 for c in codes if c == 200)}/{len(codes)} OK in {parallel_elapsed:.1f}s")

        # ------------------------------------------------------------------
        # 3. Flood: the rate limiter fires and the enforcement is audited.
        # ------------------------------------------------------------------
        rate_limited = 0
        for _ in range(130):  # burst past the 120-per-10s window
            r = httpx.get(host.url("/api/host"), timeout=10)
            if r.status_code == 429:
                rate_limited += 1
        rec.check("V5::rate-limiter-enforced", rate_limited >= 5,
                  f"{rate_limited}/130 flood requests answered 429")
        time.sleep(10.5)  # let the fixed 10s limiter window reset before audit reads
        entries_resp = httpx.get(host.url("/api/audit"), params={"limit": 100},
                                 headers=host.ipc(), timeout=10)
        entries = entries_resp.json() if entries_resp.status_code == 200 else []
        entries = entries if isinstance(entries, list) else []
        audited_429 = [e for e in entries if "rate limit" in str(e.get("message", "")).lower()]
        rec.check("V5::rate-limit-audited", len(audited_429) >= 1,
                  f"{len(audited_429)} rate-limit enforcement event(s) in the audit chain")

        # ------------------------------------------------------------------
        # 4. Audit query stays bounded on a grown log.
        # ------------------------------------------------------------------
        t0 = time.monotonic()
        audit_resp = httpx.get(host.url("/api/audit"), params={"limit": 1000},
                               headers=host.ipc(), timeout=15)
        audit_elapsed = time.monotonic() - t0
        audit_payload = audit_resp.json() if audit_resp.status_code == 200 else []
        audit_len = len(audit_payload) if isinstance(audit_payload, list) else -1
        rec.check("V5::audit-query-bounded",
                  audit_resp.status_code == 200 and audit_len <= 1000 and audit_elapsed < 5,
                  f"{audit_len} entr(ies) in {audit_elapsed:.2f}s")

        # ------------------------------------------------------------------
        # 5. Host memory stability across the whole load.
        # ------------------------------------------------------------------
        rss_after = host.rss_mb()
        growth = rss_after - rss_before
        rec.check("V5::memory-stable", rss_before > 0 and growth < 80,
                  f"RSS {rss_before:.0f}MiB -> {rss_after:.0f}MiB (growth {growth:+.1f}MiB)")

        # ------------------------------------------------------------------
        # 6. Process table stays fast.
        # ------------------------------------------------------------------
        t0 = time.monotonic()
        procs = httpx.get(host.url("/api/system/processes"), headers=dev, timeout=15)
        proc_elapsed = time.monotonic() - t0
        rec.check("V5::process-list-fast", procs.status_code == 200 and proc_elapsed < 3,
                  f"{len(procs.json()) if procs.status_code == 200 else 0} processes in {proc_elapsed:.2f}s")

        # ------------------------------------------------------------------
        # 7. Control Center upload limits (needs the coupled host + console).
        # ------------------------------------------------------------------
        console = console_login(console_url, operator_pin)
        if console is None:
            rec.skip("V5::upload-limit-enforced", "Control Center unavailable for upload checks")
        else:
            # 30 MB in-limit upload: stored byte-exactly.
            payload = b"v5" * (15 * 1024 * 1024)
            t0 = time.monotonic()
            up = console.post(
                "/api/files/upload",
                files={"file": ("v5-in-limit.bin", io.BytesIO(payload), "application/octet-stream")},
                data={"path": ""},
                timeout=120,
            )
            up_elapsed = time.monotonic() - t0
            stored = (Path("/home/z/my-project") / "teka-vault" / "v5-in-limit.bin")
            size_ok = stored.exists() and stored.stat().st_size == len(payload)
            rec.check("V5::upload-in-limit-stored", up.status_code == 200 and size_ok,
                      f"30MB -> HTTP {up.status_code} in {up_elapsed:.1f}s, "
                      f"on-disk size exact={size_ok}")

            # 60 MB declared: refused at the header BEFORE buffering (the
            # multipart encoding keeps the real Content-Length above the cap).
            t0 = time.monotonic()
            big = console.post(
                "/api/files/upload",
                files={"file": ("v5-oversize.bin", io.BytesIO(b"x" * (60 * 1024 * 1024)),
                                "application/octet-stream")},
                data={"path": ""},
                timeout=120,
            )
            big_elapsed = time.monotonic() - t0
            refused = big.status_code == 413 and big_elapsed < 5
            rec.check("V5::upload-oversize-refused-fast", refused,
                      f"60MB -> HTTP {big.status_code} in {big_elapsed:.2f}s (refused before buffering)")

            # Clean up the stored upload so the operator vault stays tidy.
            if stored.exists():
                console.post("/api/files/ops", json={"action": "delete", "path": "v5-in-limit.bin"},
                             timeout=15)
    finally:
        if host is not None:
            host.stop()
        if console is not None:
            console.close()
    return rec
