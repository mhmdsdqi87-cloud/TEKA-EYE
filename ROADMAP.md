# TEKA EYE — Roadmap

Seven milestones carry TEKA EYE from an empty repository to a portable, audited, dual-component product. This document states the scope of each milestone, its current status, and the acceptance criteria that define done. Status labels are used honestly and literally:

| Label | Meaning |
| --- | --- |
| `DELIVERED` | Implemented and exercised in the Control Center (Next.js PWA + local API) today. |
| `IN REPO (host-side)` | Real code scaffolding and core modules exist in the repository and are wired to their interfaces, but end-to-end behavior requires the Windows capture agent on a live host; not yet validated in production conditions. |
| `PLANNED` | Specified and scripted, not yet complete. |

## Status Overview

| Milestone | Theme | Status |
| --- | --- | --- |
| M1 | Init, shell, theme, dashboard | `DELIVERED` |
| M2 | Hardware monitoring + live updates | `DELIVERED` |
| M3 | Local API + WebSocket + secure pairing | `DELIVERED` |
| M4 | Mobile PWA + device management + diagnostics | `DELIVERED` |
| M5 | Desktop viewing + authorized input | `IN REPO (host-side)` — consent-gated modules ready, network surface planned for 0.3 |
| M6 | File + process management | `DELIVERED` |
| M7 | Security audit + automated tests + portable packaging | `DELIVERED` (v0.2 hardening) — see below |
| H1 | **v0.2 Security hardening** — capability authorization, operator console auth, real kill switch, tamper-evident audit | `DELIVERED` (see CHANGELOG 0.2.0) |

## H1 — v0.2 Security Hardening — `DELIVERED`

An independent three-way audit (Python host, Control Center API, config/docs) found that the permission matrix was dead code, the Control Center API had zero authentication, the kill switch never contacted the host, and the documentation overclaimed. Everything below is implemented, tested and documented in `CHANGELOG.md`:

- Capability-based authorization wired on every privileged host endpoint; client-supplied `profile` and `allow_protected` removed from the wire format.
- Operator PIN authentication (scrypt, HttpOnly session cookie) on every privileged Control Center route; CSRF Origin guards on both components; Host-header guard on the host.
- Emergency stop: host acknowledgement, pairing-code burn, 60-second reconnect lockout; the console reports host and local results separately.
- Final revocation: token hash destroyed, live sessions killed, no resurrection via approval.
- Hash-chained tamper-evident audit log with rotation, bounded reads, structured actor/operation/result fields, loud failures.
- Vault hardening on both sides (realpath symlink-escape rejection, reserved names, exclusive-write uploads, early size rejection).
- Session expiry (1 h, server-enforced), atomic single-use pairing claims, shared pairing alphabet.
- Real `--generate-cert` TLS CLI; LAN discovery wired in LAN mode; production proxy config in `deploy/`.
- CI (compile + pytest, typecheck + lint + bun tests + build, gitleaks), MIT LICENSE, SECURITY/CONTRIBUTING/CODE_OF_CONDUCT/CHANGELOG, `.env.example`, pinned dependencies, baselined Prisma migrations, documentation rewritten to match the code.

**Acceptance criteria (met).** 34 host authorization/audit tests pass; 10 vault sandbox tests pass; `tsc --noEmit` clean with `ignoreBuildErrors` removed; documented claims re-verified against code (see `documentation/security.md` "Known Limitations" for what remains honestly incomplete).

---

## M1 — Init, Shell, Theme, Dashboard — `DELIVERED`

**Scope.** Project initialization for both components; the Control Center application shell (layout, navigation, routing); the dark/gold design system on deep black `#080808` with gold `#C9A34A`; the host desktop shell (PySide6 main window, dashboard widgets, dark/gold theme); the main dashboard view.

**Delivered.** Control Center shell and dashboard are live in the repository root (Control Center); the host shell and theme live in `desktop/` and `host/` as real code scaffolding.

**Acceptance criteria.**

- Control Center boots, renders the navigation shell, and routes to all main views.
- Dashboard renders CPU, memory, storage, network, and uptime panels in the dark/gold theme.
- Host PySide6 window launches, applies the dark/gold theme, and hosts the dashboard widgets.
- No emojis, no external UI surprises; typography and color consistent across both components.

## M2 — Hardware Monitoring + Live Updates — `DELIVERED`

**Scope.** Core `system_monitor`; metrics pipeline from host to dashboard; live update strategy (2-second polling, configurable); CPU per-core, memory, storage, network throughput, and uptime telemetry.

**Delivered.** The Control Center local API serves real live metrics at `GET /api/system/metrics`; the dashboard refreshes on the configurable polling cycle.

**Acceptance criteria.**

- Metrics reflect the actual machine running the API (CPU load, memory, disks, network, uptime).
- Dashboard updates without manual reload; polling interval is configurable.
- Stale or missing metrics degrade gracefully (no frozen UI, clear idle state).

## M3 — Local API + WebSocket + Secure Pairing — `DELIVERED`

**Scope.** Local REST API under `/api/*`; WebSocket channel for push updates; LAN discovery via UDP beacon on port 47880; secure pairing with TEKA-XXXX-XXXX codes, QR hand-off, host approval, and single-use 10-minute TTL; hashed session tokens.

**Delivered.** REST endpoints listed in `documentation/architecture.md` are live; pairing, approval, and revocation flows work end to end against the local API and Prisma + SQLite registry; UDP beacon discovery implemented in `network/`.

**Acceptance criteria.**

- A client can discover the host on the LAN and request pairing.
- A pairing code expires after 10 minutes and cannot be reused.
- A device cannot open a session until the operator approves it on the host.
- Session tokens are stored hashed (SHA-256) and compared in constant time.
- WebSocket (or fallback polling) delivers session and metrics updates to connected clients.

## M4 — Mobile PWA + Device Management + Diagnostics — `DELIVERED`

**Scope.** Touch-first responsive PWA experience served by the repository root (Control Center) (portrait and landscape, manifest and icons under `public (repo root)`); device registry management (list, approve, revoke); connection diagnostics.

**Delivered.** The Control Center is fully usable from a phone browser on the same LAN; device management views cover pairing state, approval, and revocation; diagnostics surface host reachability and API health.

**Acceptance criteria.**

- All primary flows (dashboard, monitor, files, processes, pairing) complete on a phone-sized viewport.
- PWA manifest and icons serve under `public (repo root)`; installable on Android and iOS home screens.
- Devices can be listed, approved, and revoked from the PWA.
- Diagnostics report whether the host API is reachable and why a connection failed when it is not.

## M5 — Desktop Viewing + Authorized Input — `IN REPO (host-side)`

**Scope.** Core `desktop_capture` and `input_manager`; consent-gated desktop streaming from the Windows host; authorized remote input (mouse and keyboard) under CONTROLLER profile; visible on-screen session indicator on the host.

**Delivered.** Real code scaffolding and core modules for capture and input exist in `core/`, wired to the host shell in `host/` and surfaced in the Control Center session flow. End-to-end behavior requires the Windows capture agent on a live host.

**Acceptance criteria.**

- A remote session cannot start without an explicit consent step at the host.
- While streaming, a visible indicator is shown on the host screen.
- Input injection executes only within an active, consented, authorized session and under a profile that grants it.
- Frame stream and input latency are acceptable over LAN for practical use (target: interactive on a 100 Mbps LAN).
- Explicitly labeled in all user-facing surfaces: requires the Windows host agent.

## M6 — File + Process Management — `DELIVERED`

**Scope.** Core `file_manager` and `process_manager`; remote file browsing, upload, download, and operations confined to a sandboxed vault root; process listing and termination with a protected-process list.

**Delivered.** `GET /api/files/list`, `POST /api/files/ops`, `GET /api/files/download`, and `POST /api/files/upload` are live with vault-root enforcement; `GET /api/system/processes` and `POST /api/system/processes/kill` are live with protected-process filtering.

**Acceptance criteria.**

- File views resolve only inside the vault root; path traversal attempts are rejected and audited.
- Upload, download, rename, move, copy, and delete operate correctly within the vault.
- Process termination is refused for entries on the protected list and every kill is audited.
- Long operations report progress and cannot be double-submitted.

## M7 — Security Audit + Automated Tests + Portable Packaging — Partially delivered

**Scope.** Security hardening and audit coverage; pytest unit, integration, and security suites in `tests/`; PyInstaller spec and Windows build script in `packaging/` producing the `TEKA_EYE_USB/` portable layout (manual launch only, no autorun).

**Delivered.** The pytest suite covers unit, integration, and security cases; security documentation (`documentation/security.md`) defines the threat model, controls, and non-goals; the audit log implementation and its PWA view are live; the PyInstaller spec and `packaging/build_windows.bat` are scripted and assembled in the repository.

**Remaining.** The packaged USB edition must be validated on clean Windows machines; audit review procedures and penetration-style tests of the LAN surface must be run against a live host agent.

**Acceptance criteria.**

- `pytest` passes on a clean Python 3.12 environment; security tests cover pairing TTL, token hashing, path traversal, profile enforcement, and rate limits.
- `packaging/build_windows.bat` produces a `TEKA_EYE_USB/` tree that launches manually from a USB drive with no installation and no autorun.
- Audit log captures pairing, sessions, file operations, and process actions — and never contains passwords, tokens, keys, or file contents.
- Emergency stop terminates all sessions across all connected clients and is itself audited.
