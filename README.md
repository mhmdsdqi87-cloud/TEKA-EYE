<div align="center">

<img src="assets/teka_eye_logo.png" alt="TEKA EYE logo" width="88"/>

# TEKA EYE

<img src="docs/assets/banner.svg" alt="TEKA EYE INIT SEQUENCE — animated banner" width="720"/>

**Offline-first, consent-gated computer management for your own LAN.**
**قراره بترکونیممم — no cloud, no accounts, no phone-home.**

[![CI](https://github.com/mhmdsdqi87-cloud/TEKA-EYE/actions/workflows/ci.yml/badge.svg)](https://github.com/mhmdsdqi87-cloud/TEKA-EYE/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-C9A34A.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12+-00FF66.svg)](https://www.python.org)
[![Next.js](https://img.shields.io/badge/next.js-16-black)](https://nextjs.org)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20LAN-blue)](#)
[![Security](https://img.shields.io/badge/security-capability%20authz%20%2B%20audit%20chain-C9A34A)](documentation/security.md)

</div>

---

## What is TEKA EYE?

TEKA EYE is a **privacy-first, offline-first platform for managing your own Windows machines over a local network** — a phone, tablet or second PC becomes a live operator console for the machine on your bench: system telemetry, process management, a sandboxed file vault, QR device pairing and a real emergency kill switch.

It is one product with two components:

| Component | Where | Stack | Role |
| --- | --- | --- | --- |
| **Host Agent** | `host/` + `core/` + `security/` + `desktop/` | Python 3.12 · FastAPI :8787 · PySide6 | The machine being managed: consent-gated capture, sandboxed vault, process manager, device registry, hash-chained audit log, and the cinematic **INIT SEQUENCE** boot |
| **Control Center** | `src/` (repo root) | Next.js 16 · TypeScript · Tailwind 4 · Prisma/SQLite · PWA | The operator console: live dashboard, monitor, processes, files, devices, security center — behind an operator PIN |

Everything runs **on the LAN**. No cloud relay, no third-party servers, no telemetry, no accounts.

## The INIT SEQUENCE

Every host boot opens with a 20-second cinematic startup — matrix rain, a scanning aperture-eye, a terminal feed reporting **genuine** initialization tasks (config validation, vault verification, audit-chain arming, API online check, first metrics sample), glitch transitions and a cross-fade handoff into the console. `ESC` skips. `M` mutes (persisted).

| Boot | Reveal | Scan | Lock | Complete | Handoff |
| --- | --- | --- | --- | --- | --- |
| ![boot](preview/splash/frame_0008_t00.80_boot.png) | ![reveal](preview/splash/frame_0026_t02.60_reveal.png) | ![scan](preview/splash/frame_0120_t12.00_scan.png) | ![lock](preview/splash/frame_0162_t16.20_lock.png) | ![complete](preview/splash/frame_0183_t18.30_complete.png) | ![handoff](preview/splash/frame_0196_t19.60_handoff.png) |

*Real rendered frames of the PySide6 INIT SEQUENCE (`tools/splash_preview.py`).*

## Security Architecture

Authentication and authorization are **separate layers**, and neither trusts the client:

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

**Capability matrix (devices):**

| Capability | VIEWER | OPERATOR | CONTROLLER | ADMIN |
| --- | :-: | :-: | :-: | :-: |
| Read metrics / process list | ✓ | ✓ | ✓ | ✓ |
| Terminate non-protected processes | — | ✓ | ✓ | ✓ |
| File vault read / write | — | ✓ / ✓ | ✓ / ✓ | ✓ / ✓ |
| Desktop view + input (consent-gated) | — | — | ✓ | ✓ |
| Approve / revoke devices, read audit | — | — | — | ✓ |
| Emergency stop | — | — | — | ✓ |

The full model — threat table, CSRF/rebinding defenses, tamper-evident audit, honest limitations — lives in [`documentation/security.md`](documentation/security.md). Every claim there is backed by the test suites: **44 Python security tests** (`tests/security/`) and **10 sandbox tests** (`tests/node/`), plus CI on every push.

## Quickstart

### Control Center (operator console)

```bash
cp .env.example .env      # adjust if needed
bun install               # or: npm install
bun run db:deploy         # apply committed Prisma migrations
bun run dev               # http://localhost:3000
```

First launch asks for an **operator PIN** (stored only as a scrypt hash). Everything privileged behind it.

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

## Roadmap

| Milestone | Status |
| --- | --- |
| **0.1 — Secure Core** (authn/authz, pairing, vault, sessions, audit, kill switch) | ✅ delivered & hardened |
| **0.2 — Operational Stability** (operator console auth, real emergency stop, migrations, CI, release docs) | ✅ this release |
| **0.3 — Remote Desktop** (consent-gated streaming, authorized input, per-frame authorization) | modules ready, network surface planned |
| **1.0 — Public Release** (installer, portable edition, security review, release notes) | planned |

Detailed milestones: [`ROADMAP.md`](ROADMAP.md).

## Contributing

Security and correctness fixes are the highest-value contributions. Read [`CONTRIBUTING.md`](CONTRIBUTING.md), keep changes small, and never weaken a security control to make a test pass. Vulnerabilities go through [`SECURITY.md`](SECURITY.md) — never public issues.

## License

[MIT](LICENSE) — © mohammad sadeghi. Use it on machines you own or are authorized to administer; the license grants no exemption from the law.

<div align="center">

`[ TEKA EYE · INIT SEQUENCE COMPLETE_ ]`

</div>
