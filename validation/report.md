# TEKA EYE — REAL ENVIRONMENT VALIDATION REPORT

- Generated: 2026-12-07T12:35:05.045855+00:00
- Platform: Linux 5.10.134-013.15.kangaroo.al8.x86_64
- Host version: 0.3.0
- Overall verdict: **PASS** (59 passed, 0 failed, 0 skipped of 59 checks)

| Scenario | Verdict | PASS | FAIL | SKIP |
|---|---|---|---|---|
| V1 — Restart recovery — the host must come back exactly as it left | **PASS** | 17 | 0 | 0 |
| V2 — Audit integrity after sudden termination (crash, power loss, tamper, sink failure) | **PASS** | 10 | 0 | 0 |
| V3 — TLS transport and certificate validation on the live host | **PASS** | 11 | 0 | 0 |
| V4 — Emergency stop and revocation under error conditions | **PASS** | 11 | 0 | 0 |
| V5 — Resource limits and performance under load | **PASS** | 10 | 0 | 0 |

## V1 — Restart recovery — the host must come back exactly as it left

| Check | Status | Detail |
|---|---|---|
| `V1::first-boot` | PASS | api up on http://127.0.0.1:8791 |
| `V1::state-created` | PASS | survivor=dev-105eddd9… revoked-candidate=dev-4550ffc1… |
| `V1::session-active-before-crash` | PASS | HTTP 200 |
| `V1::chain-valid-before-crash` | PASS | checked=9 |
| `V1::crash-simulated` | PASS | SIGKILL delivered and reaped |
| `V1::registry-survives-crash` | PASS | 2 device record(s) intact on disk |
| `V1::restart-boot` | PASS | host restarted on the same data directory |
| `V1::credential-survives-restart` | PASS | HTTP 200 with the pre-crash device token |
| `V1::sessions-cleared-after-crash` | PASS | 0 live session(s) (memory-only, no ghosts) |
| `V1::chain-survives-restart` | PASS | checked=11 (pre-crash: 9) |
| `V1::chain-continues-after-restart` | PASS | new denial audited; checked=12 |
| `V1::viewer-revoked` | PASS | HTTP 200 |
| `V1::revocation-survives-restart` | PASS | HTTP 401 with the revoked device token |
| `V1::revoked-cannot-resurrect` | PASS | HTTP 409 (state machine enforced across restarts) |
| `V1::kill-switch-fires` | PASS | HTTP 200 |
| `V1::lockout-persisted-to-disk` | PASS | lockout deadline written to the data directory |
| `V1::lockout-survives-restart` | PASS | HTTP 503 — restart cannot undo the kill switch |

## V2 — Audit integrity after sudden termination (crash, power loss, tamper, sink failure)

> NOTE: power-loss simulated: last audit line truncated mid-write at file level

| Check | Status | Detail |
|---|---|---|
| `V2::crash-mid-write` | PASS | 103 audited requests in flight, SIGKILL delivered, 105 chain line(s) on disk |
| `V2::crash-does-not-corrupt-chain` | PASS | valid=True checked=107 incomplete_tail=0 |
| `V2::chain-accepts-new-entries` | PASS | checked=108 |
| `V2::truncated-tail-repaired` | PASS | valid=True incomplete_tail=0 |
| `V2::append-after-repair-keeps-chain-valid` | PASS | checked=112 — the truncated tail no longer poisons the file |
| `V2::tamper-still-detected` | PASS | valid=False — injected content still breaks the chain |
| `V2::clean-after-restore` | PASS | valid=True |
| `V2::failed-write-never-crashes-host` | PASS | GET /api/host -> HTTP 200 with the audit sink broken |
| `V2::failed-write-never-silent` | PASS | dropped_writes=3 valid=False — the failure is surfaced, not hidden |
| `V2::recovered-after-sink-failure` | PASS | valid=True checked=118 |

## V3 — TLS transport and certificate validation on the live host

| Check | Status | Detail |
|---|---|---|
| `V3::cert-generated` | PASS | teka-eye-cert.pem + teka-eye-key.pem written |
| `V3::private-key-mode-0600` | PASS | key mode 0o600 |
| `V3::https-boot` | PASS | host serving on https://127.0.0.1:8793 |
| `V3::https-reachable-auth-enforced` | PASS | HTTP 401 — TLS is transport security, not an auth bypass |
| `V3::authenticated-over-tls` | PASS | HTTP 200 with the local IPC credential over TLS |
| `V3::tls11-refused` | PASS | handshake refused (ConnectError) |
| `V3::plaintext-refused` | PASS | no plaintext service (RemoteProtocolError) |
| `V3::wrong-hostname-rejected` | PASS | hostname mismatch refused (SSLCertVerificationError) |
| `V3::untrusted-cert-rejected` | PASS | foreign cert refused (SSLCertVerificationError) |
| `V3::cert-metadata-sane` | PASS | CN=teka-eye.local SAN=['teka-eye.local'] validity=826d |
| `V3::mismatched-key-refuses-boot` | PASS | process exited instead of serving plaintext |

## V4 — Emergency stop and revocation under error conditions

| Check | Status | Detail |
|---|---|---|
| `V4::live-session-before-stop` | PASS | HTTP 200 |
| `V4::kill-switch-verified` | PASS | HTTP 200 stopped_sessions=1 |
| `V4::host-sessions-terminated` | PASS | 0 live session(s) remain on the host |
| `V4::host-down-reported-honestly` | PASS | HTTP 502 ok=False host.error=HOST_UNREACHABLE (0.0s) |
| `V4::local-teardown-still-applied` | PASS | local={'endedSessions': 0, 'pairingCodesBurned': 0} |
| `V4::hung-host-times-out` | PASS | HTTP 502 after 5.0s (host.error=HOST_UNREACHABLE) |
| `V4::console-audit-honest-failure` | PASS | 4 critical 'host NOT confirmed' entr(ies) in the console audit |
| `V4::lockout-armed` | PASS | HTTP 200 |
| `V4::lockout-survives-host-crash` | PASS | HTTP 503 — the restored kill-switch lockout still blocks sessions |
| `V4::console-revoke-under-error` | PASS | HTTP 200 while the host is down |
| `V4::revoked-device-cannot-return` | PASS | HTTP 409 — console state machine enforced |

## V5 — Resource limits and performance under load

| Check | Status | Detail |
|---|---|---|
| `V5::session-ready` | PASS | operator session established for load traffic |
| `V5::telemetry-latency` | PASS | 60 requests, all 200; p50=9ms p95=20ms |
| `V5::concurrent-load` | PASS | 15/15 OK in 0.1s |
| `V5::rate-limiter-enforced` | PASS | 90/130 flood requests answered 429 |
| `V5::rate-limit-audited` | PASS | 90 rate-limit enforcement event(s) in the audit chain |
| `V5::audit-query-bounded` | PASS | 136 entr(ies) in 0.01s |
| `V5::memory-stable` | PASS | RSS 56MiB -> 56MiB (growth +0.7MiB) |
| `V5::process-list-fast` | PASS | 19 processes in 0.01s |
| `V5::upload-in-limit-stored` | PASS | 30MB -> HTTP 200 in 0.2s, on-disk size exact=True |
| `V5::upload-oversize-refused-fast` | PASS | 60MB -> HTTP 413 in 0.15s (refused before buffering) |
