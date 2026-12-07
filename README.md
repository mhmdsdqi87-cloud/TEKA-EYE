<div align="center">

<img src="assets/teka_eye_logo.png" alt="TEKA EYE logo" width="96"/>

# TEKA EYE

<img src="docs/assets/banner.svg" alt="TEKA EYE INIT SEQUENCE — animated banner" width="720"/>

<a href="https://github.com/mhmdsdqi87-cloud/TEKA-EYE">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=600&size=15&duration=2600&pause=800&color=C9A34A&center=true&vCenter=true&width=680&lines=%3E+INITIALIZING+TEKA+EYE+%2E%2E%2E;%3E+validating+config+%2E%2E%2E+OK;%3E+verifying+vault+sandbox+%2E%2E%2E+OK;%3E+arming+audit+chain+%2E%2E%2E+OK;%3E+API+online+%3A8787+%2E%2E%2E+OK;%3E+INIT+SEQUENCE+COMPLETE_" alt="boot sequence typing animation"/>
</a>

**Offline-first, consent-gated computer management for your own LAN.**
**قراره بترکونیممم — no cloud, no accounts, no phone-home.**

</div>

<div align="center">

[![CI](https://github.com/mhmdsdqi87-cloud/TEKA-EYE/actions/workflows/ci.yml/badge.svg)](https://github.com/mhmdsdqi87-cloud/TEKA-EYE/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-C9A34A.svg)](LICENSE)
[![Release](https://img.shields.io/badge/release-0.4.0-C9A34A)](CHANGELOG.md)
[![Stars](https://img.shields.io/github/stars/mhmdsdqi87-cloud/TEKA-EYE?style=flat&color=C9A34A)](https://github.com/mhmdsdqi87-cloud/TEKA-EYE/stargazers)
[![Forks](https://img.shields.io/github/forks/mhmdsdqi87-cloud/TEKA-EYE?style=flat&color=C9A34A)](https://github.com/mhmdsdqi87-cloud/TEKA-EYE/network/members)
[![Issues](https://img.shields.io/github/issues/mhmdsdqi87-cloud/TEKA-EYE?color=C9A34A)](https://github.com/mhmdsdqi87-cloud/TEKA-EYE/issues)

[![Python](https://img.shields.io/badge/python-3.12+-00FF66.svg)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/fastapi-%3A8787-009688)](https://fastapi.tiangolo.com)
[![PySide6](https://img.shields.io/badge/PySide6-Qt6-41CD52)](https://doc.qt.io/qtforpython/)
[![Next.js](https://img.shields.io/badge/next.js-16-black)](https://nextjs.org)
[![TypeScript](https://img.shields.io/badge/typescript-5-3178C6)](https://www.typescriptlang.org)
[![Prisma](https://img.shields.io/badge/prisma-sqlite-2D3748)](https://www.prisma.io)
[![Tests](https://img.shields.io/badge/tests-109%20passing-00FF66)](#testing--ci)
[![Security](https://img.shields.io/badge/security-capability%20authz%20%2B%20audit%20chain-C9A34A)](documentation/security.md)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20LAN-blue)](documentation/installation.md)
[![Visitors](https://img.shields.io/badge/you_are_here-localhost%3A3000-00FF66)](#)

</div>

<img src="docs/assets/teka-ticker.svg" alt="TEKA EYE security principles ticker" width="100%"/>

---

## What is TEKA EYE?

TEKA EYE is a **privacy-first, offline-first platform for managing your own Windows machines over a local network** — a phone, tablet or second PC becomes a live operator console for the machine on your bench: system telemetry, process management, a sandboxed file vault, QR device pairing and a real emergency kill switch.

Everything runs **on the LAN**. No cloud relay, no third-party servers, no telemetry, no accounts. Authentication and authorization are separate layers, and neither trusts the client.

### One product, two components

| Component | Where | Stack | Role |
| --- | --- | --- | --- |
| **Host Agent** | `host/` + `core/` + `security/` + `desktop/` | Python 3.12 · FastAPI `:8787` · PySide6 | The machine being managed: consent-gated capture, sandboxed vault, process manager, device registry, hash-chained audit log, and the cinematic **INIT SEQUENCE** boot |
| **Control Center** | `src/` (repo root) | Next.js 16 · TypeScript 5 · Tailwind 4 · Prisma/SQLite · PWA | The operator console: live dashboard, monitor, processes, files, devices, security center — behind an operator PIN |

### Feature matrix

| Feature | What it actually does | Enforced by |
| --- | --- | --- |
| **Live telemetry** | CPU, memory, disk, network and process table refreshed in real time | `psutil` sampling, capability `view.metrics` |
| **Process manager** | Inspect and terminate non-protected processes | Server-owned protected list, `processes.manage` |
| **File vault** | Upload / download / delete inside a strict path sandbox, 50 MB streaming cap | `realpath` + `lstat` + `O_NOFOLLOW` + exclusive `wx` writes |
| **QR device pairing** | Issue `TEKA-XXXX-XXXX` codes (10-min TTL, single use), approve with a profile | Rate-limited claim, server-side profile assignment |
| **Session control** | 1-hour TTL sessions, kind ≤ profile, revocation kills live sessions | Registry lookup, no client-supplied profile |
| **Emergency stop** | Burn pairing codes, lock reconnects, drop sessions — with host acknowledgement | Verified end-to-end in the test suite |
| **Audit chain** | Every sensitive action is hash-linked; verification fails loudly on tampering | SHA-256 chaining + live `/api/audit/verify` |
| **INIT SEQUENCE** | 20 s cinematic boot reporting **genuine** init tasks, `ESC` skip / `M` mute | PySide6 splash, fail-safe teardown |
| **PWA console** | Installable operator UI on any LAN device, dark cinematic theme | Next.js 16 + manifest |

## The INIT SEQUENCE

Every host boot opens with a 20-second cinematic startup — matrix rain, a scanning aperture-eye, a terminal feed reporting **genuine** initialization tasks (config validation, vault verification, audit-chain arming, API online check, first metrics sample), glitch transitions and a cross-fade handoff into the console. `ESC` skips. `M` mutes (persisted).

| Boot | Reveal | Scan | Lock | Complete | Handoff |
| --- | --- | --- | --- | --- | --- |
| ![boot](preview/splash/frame_0008_t00.80_boot.png) | ![reveal](preview/splash/frame_0026_t02.60_reveal.png) | ![scan](preview/splash/frame_0120_t12.00_scan.png) | ![lock](preview/splash/frame_0162_t16.20_lock.png) | ![complete](preview/splash/frame_0183_t18.30_complete.png) | ![handoff](preview/splash/frame_0196_t19.60_handoff.png) |

*Real rendered frames of the PySide6 INIT SEQUENCE (`tools/splash_preview.py`).*

## Architecture

```mermaid
flowchart TB
    subgraph authn["1 · AUTHENTICATION"]
        OP["Operator console<br/>loopback presence / operator PIN<br/>→ OPERATOR-CONSOLE identity"]
        DEV["Paired device<br/>SHA-256 token, constant-time compare<br/>profile from server registry"]
        PAIR["Pairing claim<br/>single-use TEKA-XXXX-XXXX code<br/>(the only bootstrap credential)"]
    end
    subgraph authz["2 · AUTHORIZATION"]
        MATRIX["Capability matrix (server-side)<br/>VIEWER → OPERATOR → CONTROLLER → ADMIN<br/>no client-supplied profile · no overrides"]
    end
    subgraph core3["3 · PROTECTED SURFACE"]
        FILES["File Vault<br/>realpath sandbox · reserved-name guard<br/>exclusive writes · 50 MB limit"]
        PROC["Process Manager<br/>server-owned protected list<br/>no override parameter"]
        SESSIONS["Sessions<br/>1 h expiry · kind ≤ profile<br/>revocation kills live sessions"]
        KILL["Emergency Stop<br/>host ack · pairing codes burned<br/>60 s reconnect lockout"]
    end
    AUDIT["Audit chain<br/>SHA-256 linked · tamper-evident<br/>rotation · loud failures · live verify"]

    OP --> MATRIX
    DEV --> MATRIX
    PAIR -->|"pending until approved"| DEV
    MATRIX --> FILES & PROC & SESSIONS & KILL
    FILES & PROC & SESSIONS & KILL --> AUDIT
```

### Lifecycle: pair → approve → operate → revoke

```mermaid
sequenceDiagram
    autonumber
    participant D as Device
    participant H as Host :8787
    participant C as Operator console
    Note over D,H: Pairing — possession of the code is the credential
    C->>H: POST /api/devices/pair/code (admin.devices)
    H-->>C: TEKA-XXXX-XXXX (10 min TTL, single use)
    D->>H: POST /api/devices/pair/claim (rate-limited, audited)
    H-->>D: pending device id + token
    C->>H: POST /api/devices/{id}/approve (admin.devices)
    Note over C,H: Operation — profile always from server registry
    D->>H: POST /api/sessions/start (token auth)
    H->>H: profile := registry[device] · TTL 1 h
    D->>H: GET /api/system/metrics (view.metrics)
    H->>H: append hash-chained audit record
    Note over C,H: Revocation — instant, destructive, audited
    C->>H: POST /api/devices/{id}/revoke (admin.devices)
    H->>H: destroy token · kill live sessions
    C->>H: POST /api/security/emergency-stop (security.emergency)
    H->>H: burn codes · 60 s reconnect lockout
    H-->>C: acknowledged
```

## Security model

**Capability matrix (devices):**

| Capability | VIEWER | OPERATOR | CONTROLLER | ADMIN |
| --- | :-: | :-: | :-: | :-: |
| Read metrics / process list | ✓ | ✓ | ✓ | ✓ |
| Terminate non-protected processes | — | ✓ | ✓ | ✓ |
| File vault read / write | — | ✓ / ✓ | ✓ / ✓ | ✓ / ✓ |
| Desktop view + input (consent-gated) | — | — | ✓ | ✓ |
| Approve / revoke devices, read audit | — | — | — | ✓ |
| Emergency stop | — | — | — | ✓ |

**Red lines** — behaviors this codebase deliberately refuses:

- No keylogging, no hidden screenshots, no capture without a visible, revocable consent session.
- No client-supplied profile: the wire format carries no `allow_protected` / profile field anywhere.
- No authorization in JavaScript: every capability check runs server-side on every request.
- No fail-open: audit failures and unreachable hosts surface as loud errors, never as silent success.
- No bootstrap takeover: first-run setup can never be claimed by an arbitrary LAN client.

The full model — threat table, CSRF/DNS-rebinding defenses, tamper-evident audit, honest limitations — lives in [`documentation/security.md`](documentation/security.md).

## Host API reference

Every endpoint except the pairing claim requires authentication; every sensitive one additionally requires a server-side capability.

| Method | Endpoint | Guard | Purpose |
| --- | --- | --- | --- |
| GET | `/api/host` | any authenticated identity | Host identity + version |
| GET | `/api/system/metrics` | `view.metrics` | CPU / memory / disk / network snapshot |
| GET | `/api/system/processes` | `view.processes` | Process table |
| POST | `/api/system/processes/kill` | `processes.manage` | Terminate a non-protected PID |
| GET | `/api/files/list` | `files.read` | Vault directory listing |
| POST | `/api/files/ops` | `files.write` | Vault create / rename / delete / upload |
| GET | `/api/devices` | `admin.devices` | Device registry |
| POST | `/api/devices/pair/code` | `admin.devices` | Issue single-use pairing code |
| POST | `/api/devices/pair/claim` | *pairing code only* | Exchange code → pending identity (audited) |
| POST | `/api/devices/{id}/approve` | `admin.devices` | Approve pending device with profile |
| POST | `/api/devices/{id}/revoke` | `admin.devices` | Destroy credential, kill live sessions |
| GET | `/api/audit` | `admin.audit` | Read audit log |
| GET | `/api/audit/verify` | `admin.audit` | Verify hash chain live |
| GET | `/api/sessions` | `admin.audit` | List sessions |
| POST | `/api/sessions/start` | device token | Open session (profile from registry) |
| POST | `/api/sessions/{id}/stop` | session owner / operator | Stop a session |
| POST | `/api/security/emergency-stop` | `security.emergency` | Full lockdown with acknowledgement |

The Control Center mirrors these through 23 typed Next.js routes (`src/app/api/**`) for browser and PWA clients — see [`documentation/architecture.md`](documentation/architecture.md).

## Quickstart

### Control Center (operator console)

```bash
cp .env.example .env      # adjust if needed
bun install               # or: npm install
bun run db:deploy         # apply committed Prisma migrations
bun run dev               # http://localhost:3000
```

First launch asks for an **operator PIN** (stored only as a scrypt hash). Everything privileged sits behind it.

### Windows Host (managed machine)

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m host.main
```

The INIT SEQUENCE plays, then the console opens and the API serves on `127.0.0.1:8787`. LAN mode is an explicit opt-in (`TEKA_EYE_ALLOW_LAN=1` + `TEKA_EYE_BIND`) — see the [installation guide](documentation/installation.md).

### Pair a phone

1. Issue a code (`TEKA-XXXX-XXXX`, 10-minute TTL, single use).
2. Claim it from the device, approve it on the console with a profile.
3. Sessions run inside the profile; revoke anytime — the credential is destroyed and live sessions die instantly.

## Testing & CI

CI runs three jobs on every push (`​.github/workflows/ci.yml`): Python host compile + tests, Control Center typecheck + lint + tests + production build, and Gitleaks secret scanning with full history.

| Suite | Count | Covers |
| --- | :-: | --- |
| `tests/security/` (pytest) | 42 | Capability authz, path traversal, audit chain tampering |
| `tests/unit/` (pytest) | 30 | Config, registry, models, vault units |
| `tests/integration/` (pytest) | 4 | Cross-layer integration |
| `desktop/splash/` (pytest) | 23 | INIT SEQUENCE timeline determinism |
| `tests/node/` (bun test) | 10 | Vault sandbox: traversal, symlinks, reserved names |
| **Total** | **109** | **All green, or CI fails** |

## Configuration Reference

<details>
<summary><strong>Host agent — <code>TEKA_EYE_*</code> variables</strong></summary>

| Variable | Purpose | Default |
| --- | --- | --- |
| `TEKA_EYE_BIND` | Bind address | `127.0.0.1` |
| `TEKA_EYE_ALLOW_LAN` | Required `1` for any non-loopback bind | `0` |
| `TEKA_EYE_PORT` | API port | `8787` |
| `TEKA_EYE_TLS_CERT` / `TEKA_EYE_TLS_KEY` | Enable HTTPS (TLS 1.2+) | unset |
| `TEKA_EYE_VAULT_ROOTS` | Host vault roots (path-separated) | `~/TekaEyeVault` |
| `TEKA_EYE_DATA_DIR` / `TEKA_EYE_LOG_DIR` | Registry, audit log, host log location | `~/.teka_eye/{data,logs}` |
| `TEKA_EYE_PAIRING_TTL` / `TEKA_EYE_SESSION_TTL` | Code / session lifetime (seconds) | `600` / `3600` |

</details>

<details>
<summary><strong>Control Center — <code>.env</code></strong></summary>

| Variable | Purpose | Default |
| --- | --- | --- |
| `DATABASE_URL` | Prisma/SQLite registry | `file:./db/custom.db` |
| `TEKA_VAULT_ROOT` | Console file-vault sandbox root | `<repo>/teka-vault` |
| `TEKA_EYE_HOST_URL` | Where the kill switch finds the host | `http://127.0.0.1:8787` |
| `TEKA_EYE_HOST_TOKEN` | Bearer token for a remote host | unset |
| `TEKA_CC_TRUST_PROXY` | `1` only behind `deploy/caddy.production` | unset |

</details>

<details>
<summary><strong>FAQ</strong></summary>

**Does it work over the internet?** No — that is a design goal, not a gap. The API binds to loopback unless you explicitly opt into LAN mode, and there is no relay, tunnel or cloud component.

**Can a paired device promote itself?** No. Profiles come from the server registry; the wire format carries no profile field, and approve/revoke requires `admin.devices`. Revocation destroys the token and kills live sessions.

**What if someone edits the audit log?** Verification fails loudly. The chain is SHA-256-linked and checkable at any time via `/api/audit/verify`; rotation keeps the chain intact across files.

**Does the kill switch work if the host is offline?** The console surfaces the failure honestly — it never fakes an "ok". When the host is reachable, the stop is acknowledged end-to-end and pairing codes are burned with a reconnect lockout.

**Why is the vault limited to 50 MB?** The vault is a streaming sandbox, not a cloud drive. The cap keeps offline-first footprints small and the security surface easy to reason about.

**Is the console Windows-only?** The *host* targets Windows (PySide6 desktop, capture engines). The *Control Center* runs in any modern browser as an installable PWA.

</details>

## Repository Layout

```text
host/            FastAPI control plane (:8787) + INIT SEQUENCE entrypoint
core/            system monitor · process manager · file vault · capture · input
security/        authn/authz · pairing · device registry · audit chain · TLS
network/         UDP LAN discovery · (experimental) signaling
desktop/         PySide6 console · cinematic INIT SEQUENCE splash
src/             Next.js 16 Control Center (PWA) + API routes
prisma/          schema + committed migrations
shared/          API models shared by host endpoints
tests/           security suites (python) · vault sandbox (bun)
packaging/       PyInstaller spec · Windows build script
deploy/          hardened production proxy config
documentation/   architecture · security · installation · user guide · splash
```

## Documentation

| Document | Contents |
| --- | --- |
| [Architecture](documentation/architecture.md) | Layers, data flow, component contracts |
| [Security Model](documentation/security.md) | Threat model, capability matrix, audit chain, honest limitations |
| [Installation](documentation/installation.md) | Console, host, LAN mode, TLS, USB edition |
| [User Guide](documentation/user-guide.md) | Daily operation walkthrough |
| [INIT SEQUENCE](documentation/splash.md) | The cinematic boot: config, phases, keys |
| [Changelog](CHANGELOG.md) | What shipped, what got fixed |
| [Security Policy](SECURITY.md) | How to report vulnerabilities |
| [Contributing](CONTRIBUTING.md) | Ground rules for PRs |
| [Roadmap](ROADMAP.md) | Detailed milestones |

## Roadmap

| Milestone | Status |
| --- | --- |
| **0.1 — Secure Core** (authn/authz, pairing, vault, sessions, audit, kill switch) | `▰▰▰▰▰▰▰▰▰▰` delivered & hardened |
| **0.2 — Operational Stability** (operator console auth, real emergency stop, migrations, CI) | `▰▰▰▰▰▰▰▰▰▰` shipped |
| **0.3 — Remote Desktop** (consent-gated streaming, authorized input, per-frame authorization) | `▰▰▰▰▰▰▱▱▱▱` modules ready, network surface planned |
| **1.0 — Public Release** (installer, portable edition, security review) | `▰▰▱▱▱▱▱▱▱▱` planned |

Detailed milestones: [`ROADMAP.md`](ROADMAP.md).

## Contributing

Security and correctness fixes are the highest-value contributions. Read [`CONTRIBUTING.md`](CONTRIBUTING.md), keep changes small, and never weaken a security control to make a test pass. Vulnerabilities go through [`SECURITY.md`](SECURITY.md) — never public issues.

## License

[MIT](LICENSE) — © mohammad sadeghi. Use it on machines you own or are authorized to administer; the license grants no exemption from the law.

<div align="center">

### The snake

<img width="100%" src="https://raw.githubusercontent.com/mhmdsdqi87-cloud/TEKA-EYE/output/github-contribution-grid-snake-dark.svg" alt="TEKA EYE contribution snake animation"/>

### Star history

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=mhmdsdqi87-cloud/TEKA-EYE&type=Date&theme=dark"/>
  <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=mhmdsdqi87-cloud/TEKA-EYE&type=Date"/>
  <img width="620" src="https://api.star-history.com/svg?repos=mhmdsdqi87-cloud/TEKA-EYE&type=Date" alt="Star history chart"/>
</picture>

</div>

---

<div align="center">

<a href="https://github.com/mhmdsdqi87-cloud/TEKA-EYE">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=600&size=14&duration=3000&pause=1000&color=00FF66&center=true&vCenter=true&width=560&lines=%60%5B+TEKA+EYE+%C2%B7+INIT+SEQUENCE+COMPLETE_%5D%60" alt="INIT SEQUENCE COMPLETE"/>
</a>

**[ ▲ Back to top ](#teka-eye)**

</div>
