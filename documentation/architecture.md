# TEKA EYE — Architecture

TEKA EYE is a two-component system: a **Control Center** (Next.js 16 + TypeScript PWA with a local REST API) and a **Windows host** (PySide6 shell + FastAPI local server on port 8787). They communicate directly over the local network. There is no cloud relay, no intermediary service, and no internet dependency.

## The Five Layers

The system is organized into five layers. Each layer maps to concrete modules in the repository.

| Layer | Responsibility | Concrete modules |
| --- | --- | --- |
| **Presentation** | User interfaces: the responsive PWA and the host desktop shell. | the repository root (Control Center) (Next.js app router pages, dashboard, monitor, file manager, device pairing, audit views); `desktop/` (PySide6 main window, dashboard widgets, dark/gold theme) |
| **Application** | HTTP/API surface and orchestration: request handling, session lifecycle, routing between clients and core services. | `host/` (FastAPI local server, port 8787); `the repository root (Control Center) src/app/api/*` (local REST API under `/api/*`) |
| **Core** | Domain services that do the actual work on the host machine. | `core/system_monitor`, `core/desktop_capture`, `core/input_manager`, `core/file_manager`, `core/process_manager` |
| **Communication** | Discovery and transport inside the LAN. | `network/` (UDP beacon discovery on port 47880, local signaling registry); REST and WebSocket channels between Control Center and host |
| **Security** | Identity, authorization, and accountability. | `security/` (pairing codes, token auth, permission profiles, device registry, audit log, TLS helper via `security/encryption.py`) |

Shared contracts live in `shared/` (Pydantic schemas, mirrored by the Control Center's TypeScript types) so both sides validate the same payloads.

## Component Diagram

```text
          LAN (Wi-Fi / Ethernet) — no internet required
+---------------------+                    +--------------------------------+
|   Phone / Tablet /  |                    |        WINDOWS HOST            |
|   Second PC         |                    |                                |
|                     |                    |  +--------------------------+  |
|  Control Center PWA |                    |  |  Host (PySide6 shell)    |  |
|  (the repository root (Control Center) )  |                    |  |  desktop/ main window    |  |
|  Next.js 16 + TS    |                    |  +-----------+--------------+  |
|                     |                    |              |                 |
|  - Dashboard        |   REST / WS        |  +-----------v--------------+  |
|  - System monitor   |<==================>|  |  FastAPI local server    |  |
|  - Process manager  |  port 8787 (LAN)   |  |  host/  port 8787        |  |
|  - File manager     |                    |  +-----------+--------------+  |
|  - Device pairing   |                    |              |                 |
|  - Audit view       |                    |  +-----------v--------------+  |
|  - Emergency stop   |                    |  |  Core services           |  |
|                     |                    |  |  core/ system_monitor    |  |
|  Local REST API     |                    |  |  core/ desktop_capture   |  |
|  /api/* (localhost  |                    |  |  core/ input_manager     |  |
|  :3000 + LAN)       |                    |  |  core/ file_manager      |  |
|  Prisma + SQLite    |                    |  |  core/ process_manager   |  |
|  device registry    |                    |  +--------------------------+  |
+---------------------+                    |                                |
        |                                   |  +--------------------------+  |
        |  UDP beacon 47880 (discovery)     |  |  Security                |  |
        +---------------------------------->|  |  security/ pairing,      |  |
                                            |  |  tokens, profiles,       |  |
                                            |  |  audit log, TLS helper   |  |
                                            |  +--------------------------+  |
                                            +--------------------------------+
```

Two API surfaces exist and must not be confused:

1. **Control Center local API** (`/api/*` on the PWA server, port 3000) — serves the PWA itself, persists device/session/audit state in Prisma + SQLite, and proxies operations toward the host when a host session is active.
2. **Host local API** (FastAPI, port 8787) — runs on the Windows machine, exposes core services (metrics, capture, input, files, processes), and is the authority for pairing approval.

## Control Center API Contract

All endpoints are local-network REST endpoints under `/api/*`, returning JSON. Token-authenticated endpoints require a session token issued at pairing approval.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/host` | Host information and reachability (identity, platform, API status, discovery data). |
| GET | `/api/system/metrics` | Live hardware metrics: CPU per-core, memory, storage, network throughput, uptime. |
| GET | `/api/system/processes` | Running process list with usage statistics; protected processes flagged. |
| POST | `/api/system/processes/kill` | Terminate a process by identifier; refused for protected processes; audited. |
| GET | `/api/files/list` | List a directory inside the vault root (sandboxed; traversal rejected). |
| POST | `/api/files/ops` | File operations within the vault root (rename, move, copy, delete, mkdir). |
| GET | `/api/files/download` | Download a file from the vault root. |
| POST | `/api/files/upload` | Upload a file into the vault root. |
| GET | `/api/devices` | List registered devices and their pairing/session state. |
| POST | `/api/devices` | Register a device entry (created during the pairing flow). |
| POST | `/api/devices/pair` | Request pairing with a host; validates a TEKA-XXXX-XXXX code. |
| POST | `/api/devices/approve` | Operator approves a pending device; issues a hashed session token. |
| POST | `/api/devices/revoke` | Revoke a device; terminates its sessions immediately. |
| GET | `/api/devices/pair/qr` | Render the pairing code as a QR payload for phone hand-off. |
| GET | `/api/audit` | Query the audit log (filterable by category, device, severity, time range). |
| POST | `/api/sessions/start` | Start a remote session under a permission profile (consent enforced). |
| POST | `/api/sessions/{id}/stop` | Stop a specific session; releases capture and input. |
| POST | `/api/security/emergency-stop` | Terminate all sessions and disconnect all clients immediately. |

Contract payloads are mirrored by Pydantic models in `shared/models.py` and the corresponding TypeScript types in the Control Center, so both sides fail fast on drift.

## Data Flows

### Pairing

```text
Phone (PWA)                      Host operator                    Registry (SQLite)
     |                                  |                                  |
     | 1. Discover host (UDP 47880      |                                  |
     |    beacon or direct URL)         |                                  |
     |----------------------------------|                                  |
     | 2. Request pairing code          |                                  |
     |--------------------------------->|                                  |
     |    TEKA-XXXX-XXXX issued         |                                  |
     |    (10-min TTL, single use)      |                                  |
     |<---------------------------------|                                  |
     | 3. QR payload via                |                                  |
     |    /api/devices/pair/qr          |                                  |
     |<---------------------------------|                                  |
     | 4. Submit code via               |                                  |
     |    /api/devices/pair             |                                  |
     |-------------------------------------------------------------------->|
     |                                  | 5. Approval prompt on host       |
     |                                  |<---------------------------------|
     |                                  | 6. Approve (or reject)           |
     |                                  |--------------------------------->|
     | 7. Token issued (hashed          |                                  |
     |    at rest, SHA-256)             |                                  |
     |<--------------------------------------------------------------------|
     | 8. Session opens under a         |                                  |
     |    permission profile            |                                  |
```

Key properties: the code expires in 10 minutes and cannot be reused; no session token exists until the operator approves; rejection and expiry are audited.

### Remote Session (view or control)

```text
PWA (client)            Control Center API            Host API (8787)        Core
    |                          |                            |                 |
    | 1. POST /api/sessions/   |                            |                 |
    |    start (profile)       |                            |                 |
    |------------------------->|                            |                 |
    |                          | 2. Consent request to host |                 |
    |                          |--------------------------->|                 |
    |                          |    (operator accepts on    |                 |
    |                          |     host screen; indicator)|                 |
    |                          |<---------------------------|                 |
    |                          | 3. Activate core service   |                 |
    |                          |    (capture and/or input,  |                 |
    |                          |     per profile)           |                 |
    |                          |                          4. desktop_capture |
    |                          |                          |  input_manager   |
    |                          |<---------------------------|-----------------|
    | 5. Frames / metrics      |        stream over LAN     |                 |
    |<-------------------------|<---------------------------|                 |
    | 6. Input events          |                            |                 |
    |------------------------->|--------------------------->|                 |
    |                          |        (validated against  |                 |
    |                          |         profile and focus) |                 |
    | 7. POST /api/sessions/   |                            |                 |
    |    {id}/stop or          |                            |                 |
    |    emergency-stop        |                            |                 |
    |------------------------->|  release capture + input,  |                 |
    |                          |  write audit entry         |                 |
```

Every step that changes authorization state (start, consent, stop, emergency stop) writes an audit entry.

## Refresh Strategy

- The dashboard and system monitor poll `GET /api/system/metrics` on a **2-second default interval**, configurable in the Control Center settings (the interval is a client-side setting; the API itself stays stateless per request).
- Process and file views refresh on demand plus on navigation; long operations poll their job status.
- Session state changes (start/stop/consent) are delivered through the WebSocket channel when available; polling is the fallback so the PWA remains functional on restrictive networks.
- Polling pauses automatically when the tab is hidden, resuming on focus, to keep LAN traffic negligible at idle.

## Host Threading and Background Workers

The host (`host/` + `core/`) separates the GUI from the API and the heavy work:

- **FastAPI server thread** — the local API on port 8787 runs in its own thread/process, so a slow client request never blocks the PySide6 shell.
- **Monitor worker** — `core/system_monitor` samples hardware counters on a background cadence and publishes a latest-snapshot cache; API reads are cache reads, never live blocking sampling.
- **Capture worker** — `core/desktop_capture` grabs, encodes, and ships frames on its own thread with a bounded queue; frames are dropped, never queued without limit, under slow consumers.
- **Input manager** — `core/input_manager` serializes injected events through a single worker to preserve ordering and to enforce the active-session gate.
- **File operations** — long transfers run as tracked jobs with progress, cancellable from the API.
- **GUI thread isolation** — all cross-thread communication into the PySide6 shell uses signal/slot queuing; no core worker touches widgets directly.

## Data Stores

| Store | Technology | Location | Contents |
| --- | --- | --- | --- |
| Device and session registry | Prisma + SQLite (`db/*.db`) | Control Center (the repository root (Control Center), `db/`) | Devices, pairing state, session tokens (hashed), permission profiles |
| Audit log | JSON-Lines (append-only) | Host data directory (`TEKA_EYE_USB/data` in the portable edition) | Timestamped events: pairing, approvals, revocations, session start/stop, file operations, process kills, emergency stop |

The registry is the source of truth for "which devices may talk to which host." The audit log is append-only and intentionally human-readable; it is the evidence trail for everything else. Secrets (pairing codes in flight, session tokens) are never persisted in plaintext — tokens are stored as SHA-256 hashes — and audit entries never contain secrets, credentials, or file contents (see `documentation/security.md`).

## Transport Security

Devices and the Windows host communicate over TLS using a self-signed LAN certificate generated by `security/encryption.py`. Note: the sandbox Control Center preview runs plain HTTP on localhost for development convenience; TLS enforcement is part of the host agent deployment, where the host serves its API over HTTPS on port 8787.
