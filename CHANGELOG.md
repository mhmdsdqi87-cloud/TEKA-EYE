# Changelog

All notable changes to TEKA EYE are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com) and the
project adheres to [Semantic Versioning](https://semver.org).

## [0.2.0] — 2026-12-07

### Security (the hardening release)

- **Capability-based authorization on the host.** Every privileged
  endpoint now checks a capability derived from the device's
  server-side profile (`security/permissions.py`). Previously the
  permission matrix existed but was never wired — any approved device,
  even a VIEWER, could kill processes, empty the vault, approve devices
  and trigger the kill switch.
- **Client-controlled escalation removed.** The session-start wire
  format no longer carries a `profile` field and the kill endpoint no
  longer accepts `allow_protected`. Session profiles come only from the
  operator-assigned registry entry; the protected-process list is
  server-owned and absolute.
- **Operator authentication for the Control Center.** All privileged
  Control Center routes required no credentials at all (a 4-request
  unauthenticated chain could mint an ADMIN device). The console is now
  behind a scrypt-hashed operator PIN with HttpOnly SameSite=Strict
  sessions (8h TTL) and a first-run setup flow.
- **Real Emergency Stop.** The Control Center kill switch now calls the
  Python host with a 5-second timeout and reports host acknowledgement
  separately from local cleanup; the host burns live pairing codes and
  engages a 60-second reconnect lockout. A database-only update is no
  longer reported as success.
- **Revocation is final.** Revoking a device destroys its stored token
  hash, terminates its live sessions immediately, and re-approval of
  revoked devices is refused (they must re-pair).
- **Session-kind authorization.** VIEWER devices cannot open CONTROL or
  FILES sessions; sessions carry a server-enforced 1-hour expiry.
- **CSRF and DNS-rebinding defenses.** Origin guard on every mutating
  route (host and console), strict Host-header allow-list on the host in
  loopback mode.
- **Tamper-evident audit.** The host audit log is hash-chained
  (SHA-256 per entry, `prev_hash` + `entry_hash`) with live verification,
  size-based rotation, bounded tail reads, structured
  actor/operation/result fields, and loud (never silent) failure
  accounting. Fabricated "security armed" seed events removed from the
  Control Center audit.
- **Vault containment hardened on both sides.** TypeScript vault resolves
  through `fs.realpath` and rejects symlink escapes; reserved Windows
  device names, control characters and trailing dots are rejected;
  uploads use exclusive writes (409 on conflict) and reject oversized
  bodies at the Content-Length header before buffering; the Python vault
  gained the same leaf-name validation.
- **Session-bound capture/input.** Every frame and every injected event
  re-validates the session; stopping, expiring or revoking a session
  releases capture and input control immediately; a thread-safe GUI
  indicator now reflects capture state.
- **Rate limiting no longer spoofable.** Client-supplied
  `X-Forwarded-For` is trusted only behind the explicit
  `TEKA_CC_TRUST_PROXY=1` deployment; a global per-route ceiling blunts
  floods; the previously unprotected routes are covered.
- Pairing codes generated on the host and the Control Center now share
  one alphabet (the host previously emitted `L`, which the Control
  Center could never validate).

### Fixed

- `NextResponse` import missing in the file upload route: uploads wrote
  files and audit rows, then answered HTTP 500. Download error paths
  crashed the same way. Both fixed; `typescript.ignoreBuildErrors`
  removed so type errors fail the build again.
- Remote pairing was impossible over LAN (the claim endpoint demanded a
  device token from a device that has none). The pairing code is now the
  bootstrap credential, strictly rate-limited.
- The pairing-code single-use check had a check-then-act race; the burn
  is now an atomic conditional update.
- `python -m security.encryption --generate-cert` was a documented
  no-op; the CLI is now real.

### Changed

- 17 unused npm dependencies removed; `prisma` moved to devDependencies.
- Python requirements pinned (exact for the tested core, bounded ranges
  for the Windows GUI stack).
- Prisma migrations introduced (`prisma/migrations/0001_security_core`);
  production workflow is `prisma migrate deploy`, not `db push`.
- LAN discovery responder wired to host startup in LAN mode; host
  console shows live session list and capture indicator.

## [0.1.0] — 2026-12-06

### Added

- TEKA EYE Control Center (Next.js 16 PWA): dashboard, system monitor,
  process manager with protected-process policy, file vault UI, QR
  pairing, security center.
- TEKA EYE host agent (Python 3.12): FastAPI control plane on :8787,
  consent-gated desktop capture and input injection modules, SHA-256
  token authentication, single-use pairing codes, JSONL audit log, UDP
  LAN discovery, PyInstaller packaging.
- Cinematic INIT SEQUENCE (PySide6 splash): 20-second presentation with
  matrix rain, aperture-eye scan stage, terminal feed driven by genuine
  initialization tasks, ESC skip, persisted mute preference.
- Path-traversal security test suite.
