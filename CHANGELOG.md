# Changelog

All notable changes to TEKA EYE are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com) and the
project adheres to [Semantic Versioning](https://semver.org).

## [0.3.0] — 2026-12-07

### Security

- **Loopback no longer implies operator identity.** The host refused
  unauthenticated remote callers but silently granted every capability to
  unauthenticated *loopback* callers — so any co-located reverse proxy (or
  an exposed gateway port with a permissive forward rule) could act as the
  physical owner. The host now requires a **local IPC secret**
  (`TEKA_EYE_LOCAL_IPC_SECRET`, or the auto-generated
  `<data_dir>/local_ipc_secret` file, mode 0600) from local first-party
  components and refuses bare-loopback operator access exactly like LAN
  access. Regression tests cover: unauthenticated loopback (401), wrong
  secret (401), correct secret (operator), and emergency stop without a
  credential (401).
- **Audit chain verification is now strict.** Previously lines that failed
  to parse or lacked `entry_hash` were silently skipped, so injected,
  replaced or appended content could pass verification. Every line inside
  the verification window must now be a well-formed chain entry; the only
  tolerated condition is a JSON-incomplete final line (crash mid-append),
  reported via `incomplete_tail` instead of being hidden.
- The self-authenticating bootstrap endpoints (`/api/devices/pair/claim`,
  `/api/sessions/start`) remain public by design: the first proves the
  single-use pairing code, the second proves the device token in the
  request body — both refuse invalid credentials with an audit entry.
- The Control Center's kill switch now presents the shared local IPC
  secret to the host (legacy `TEKA_EYE_HOST_TOKEN` still accepted).

### Fixed

- **Process termination reported honestly.** `kill_process` raised an
  unhandled `TimeoutExpired` (HTTP 500) when a terminated process stayed a
  zombie because its real parent had not reaped it — found during the live
  end-to-end run. Zombies are now treated as terminated; a process that
  demonstrably survives SIGKILL produces an explicit, audited 500 with a
  human-readable reason instead of a silent crash. Regression tests added
  (`tests/unit/test_process_kill.py`).

### Added

- **About view** in the console: product identity, design principles,
  architecture layers and the repository's topic tags, with
  reduced-motion-safe entrance animations.
- **Live end-to-end verification harness**
  (`scripts/verify_e2e_virtual_system.py`): boots the real host on a LAN
  address, then runs 45 checks across six phases — attack surface, console
  operator plane, remote control (telemetry, real process kill, vault
  operations), least privilege, audit tamper detection and the verified
  emergency stop. Run `python3 scripts/verify_e2e_virtual_system.py`.
- Console version now has a single source of truth
  (`src/lib/teka/version.ts`) used by the footer and the About view.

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
