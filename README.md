# TEKA EYE

**The Eye of Teka.** An offline-first computer management and remote desktop system for your local network. TEKA EYE lets you observe, control, and administer a Windows machine from a phone, tablet, or second PC — over Wi-Fi or Ethernet, entirely inside your own LAN. No internet. No cloud. No accounts. Your machines, your network, your data.

## Vision

Modern remote tools assume connectivity: they relay your screen, your files, and your credentials through third-party servers. TEKA EYE rejects that model. The Control Center (a progressive web app) and the Windows host communicate directly over the local network. Discovery, pairing, streaming, and file transfer never leave the subnet. The result is a management tool that works in a workshop without uplink, on a studio LAN, in an air-gapped lab, or at home during an outage — with a surface area a cloud agent can never match.

## Modules

| Module | Path | Purpose |
| --- | --- | --- |
| Control Center | `control-center/` | Next.js 16 + TypeScript PWA: dashboard, live system monitor, process manager, file manager, device pairing, security and audit views. Local REST API under `/api/*`, Prisma + SQLite device registry. |
| Host | `host/` | Windows host launcher: PySide6 shell plus a FastAPI local server on port 8787. |
| Core | `core/` | `system_monitor`, `desktop_capture`, `input_manager`, `file_manager`, `process_manager`. |
| Network | `network/` | LAN discovery (UDP beacon on port 47880) and the local signaling registry. |
| Security | `security/` | Pairing codes, token auth, permission profiles, device registry, audit log, TLS helper. |
| Desktop | `desktop/` | PySide6 main window, dashboard widgets, dark/gold theme, and the INIT SEQUENCE cinematic startup (`desktop/splash/`). |
| Shared | `shared/` | Pydantic schemas shared between host and Control Center. |
| Tests | `tests/` | pytest unit, integration, and security tests. |
| Packaging | `packaging/` | PyInstaller spec and Windows build script producing the `TEKA_EYE_USB/` portable layout. |
| Documentation | `documentation/` | Architecture, security, installation, and user guides. |

## Feature Set

- **INIT SEQUENCE** — a ~20 second cinematic startup: matrix rain over pure black, the golden eye materializing with a glitch reveal, a futuristic iris-scan reticle, and terminal-style status messages that report the host's *genuine* initialization (config, vault, audit chain, API server, first metrics sample). ESC skips, `M` mutes (persisted), and the sequence cross-fades into the console. Fully configurable via `~/.teka_eye/splash.json` and `TEKA_EYE_SPLASH*` environment variables — see `documentation/splash.md`.
- **Dashboard** — CPU, memory, storage, network, and uptime at a glance, refreshed on a 2-second polling cycle (configurable).
- **System monitor** — per-core load, memory pressure, top processes, disk and network throughput.
- **Process manager** — inspect and terminate processes, guarded by a protected-process list.
- **File manager** — browse, transfer, and operate on files inside a sandboxed vault root, with path-traversal defense.
- **Device pairing** — TEKA-XXXX-XXXX pairing codes with QR hand-off, host approval, and revocation.
- **Access control** — VIEWER / OPERATOR / CONTROLLER / ADMIN permission profiles; hashed session tokens; rate limiting.
- **Audit log** — JSON-Lines record of pairing, sessions, file operations, and process actions. Never logs secrets or file contents.
- **Desktop viewing and input** — consent-gated screen streaming and remote input, delivered through the Windows host agent.
- **Emergency stop** — one action that terminates all active sessions and disconnects every client.

## Architecture at a Glance

```text
+--------------------------------------------------------------+
|                     PRESENTATION                             |
|   Control Center PWA (Next.js, phone/tablet/second PC)       |
|   Windows Host GUI (PySide6 dashboard, dark/gold theme)      |
+------------------------------+-------------------------------+
                               |
+------------------------------v-------------------------------+
|                     APPLICATION                              |
|   FastAPI host server (port 8787)  |  Control Center /api/*  |
+------------------------------+-------------------------------+
                               |
+------------------------------v-------------------------------+
|                         CORE                                 |
|  system_monitor  desktop_capture  input_manager              |
|  file_manager    process_manager                             |
+------------------------------+-------------------------------+
                               |
+------------------------------v-------------------------------+
|                     COMMUNICATION                            |
|  UDP beacon discovery (47880) | local signaling | REST/WS    |
+------------------------------+-------------------------------+
                               |
+------------------------------v-------------------------------+
|                       SECURITY                               |
|  pairing codes | tokens | profiles | audit log | TLS helper  |
+--------------------------------------------------------------+
```

## Brand

Deep black `#080808`, gold `#C9A34A`, minimalist geometric type. The UI is dark-first on both the PWA and the host desktop shell. Palette:

| Role | Hex |
| --- | --- |
| Background (deep black) | `#080808` |
| Accent (gold) | `#C9A34A` |
| Surfaces | dark neutrals derived from `#080808` |
| States | gold for active/attention, muted gray for idle |

## Quick Start

### Control Center (PWA)

Requires Bun (or Node.js 20+).

```bash
cd control-center
bun install
bun run db:push     # initialize the Prisma + SQLite registry
bun run dev         # serves the PWA and local API on http://localhost:3000
```

Open `http://localhost:3000` on the Control Center machine, or the same URL from a phone on the same LAN. Set `TEKA_VAULT_ROOT` to define the sandboxed file-vault directory.

### Windows Host

Requires Python 3.12+ on Windows.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m host.main
```

The host shell opens and the local API listens on port 8787. Allow port 8787 through the Windows Firewall for private networks so LAN clients can reach it.

## Repository Structure

```text
TEKA-EYE/
    control-center/   Next.js 16 + TypeScript PWA and local REST API
    host/             Windows host launcher (PySide6 shell + FastAPI, port 8787)
    core/             system_monitor, desktop_capture, input_manager, file_manager, process_manager
    network/          LAN discovery (UDP beacon 47880), local signaling registry
    security/         pairing codes, token auth, permission profiles, audit log, TLS helper
    desktop/          PySide6 main window, dashboard widgets, dark/gold theme
    shared/           pydantic schemas and models
    tests/            pytest unit, integration, and security tests
    packaging/        PyInstaller spec + Windows build script (TEKA_EYE_USB/ layout)
    documentation/    architecture, security, installation, user guide
    assets/           brand SVG logo
    requirements.txt  Python host dependencies
```

## Status

Delivered today, in the Control Center (Next.js PWA + local API): live hardware metrics, process listing and termination, vault-root file manager with upload/download and operations, device pairing with approval and revocation, permission profiles, audit log, emergency stop, and the responsive mobile PWA experience.

Delivered as real code scaffolding and core modules, gated behind the Windows capture agent: the host shell (`host/`, `desktop/`), desktop streaming, and authorized input control. These components are complete at the interface and logic level but require the Windows capture agent on a live host to exercise end to end; they have not been validated in production conditions.

Planned and scripted: the PyInstaller portable USB build (`packaging/`), which assembles the `TEKA_EYE_USB/` layout for manual launch from a USB drive. See `ROADMAP.md` for the milestone-by-milestone status.

## Security Stance

TEKA EYE is built on explicit consent and visible control: every client is paired with a code generated by the host operator and approved on the host; every session runs under a scoped permission profile; every action lands in the audit log; every active session is visibly indicated on the host screen; and an emergency stop cuts all access at once.

Non-goals, permanently:

- **No keylogging.** TEKA EYE never records keystrokes outside an authorized, consented, visibly indicated input session.
- **No covert capture.** Screen access requires a live consent step and shows an on-screen indicator while active.
- **No stealth.** No hidden processes, no silent installation, no concealment from the machine owner.
- **No cloud.** No internet relay, no telemetry, no third-party servers, no accounts.

## License

MIT. See the license file in the repository root.
