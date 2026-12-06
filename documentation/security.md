# TEKA EYE — Security Model

TEKA EYE grants real power over a real machine: screen access, input control, file transfer, and process termination. The security model is therefore built on four principles: **explicit consent, least privilege, visible control, and full accountability**. Nothing is hidden from the machine owner; nothing runs without authorization; everything authorized is recorded.

## Threat Model

TEKA EYE operates exclusively on a local network. The adversaries the model accounts for:

| Adversary | Position | Capability | Primary defense |
| --- | --- | --- | --- |
| Rogue device on the Wi-Fi | Any device that joins the same LAN (guest network, compromised IoT, neighbor on an open AP) | Can see broadcast traffic, can attempt to reach the host API on port 8787 and the Control Center on port 3000 | Pairing codes with TTL, host approval gate, token requirement, rate limiting, TLS |
| Eavesdropper on the LAN | Passive listener on the same subnet | Can observe unencrypted traffic | TLS between devices and the Windows host |
| Stolen or borrowed phone | A previously paired device outside the owner's control | Holds a session token | Revocation list, token hashing (no token extraction from the registry), emergency stop |
| Malicious client after pairing | A paired device attempting actions beyond its profile | Attempts file access outside the vault, kills protected processes, escalates profile | Permission profile enforcement server-side, vault-root sandboxing, protected process list, audit trail |
| Curious insider | Someone with brief physical access to the host | Attempts silent setup or concealment | Visible session indicators, GUI-based approval, audit log, no-stealth design |

Out of scope: internet-facing attacks (there is no internet-facing surface), physical hardware attacks, and attacks on the operating system itself.

## Controls

### Pairing Codes

Pairing uses human-readable codes in the form `TEKA-XXXX-XXXX`. Properties:

- **10-minute TTL** — an unused code expires 10 minutes after generation.
- **Single use** — a code that completes pairing is burned and cannot be reused.
- **QR hand-off** — `GET /api/devices/pair/qr` renders the code as a QR payload so the phone never types it manually.
- **Rate limiting** — repeated failed pairing attempts from one address are throttled and audited.

### Host Approval Requirement

A code alone never grants access. Every new device sits in a **pending** state until the operator explicitly approves it on the host. The operator sees the device name and platform before deciding. Reject and expire outcomes are recorded in the audit log. No approval, no token, no session — there is no bypass.

### Hashed Session Tokens

Session tokens are the credential of a paired device:

- Tokens are **hashed with SHA-256** before storage; the registry never holds a plaintext token.
- Token comparison uses a **constant-time compare** to prevent timing oracles.
- Revocation deletes the hashed token and terminates the device's sessions immediately.
- Tokens are scoped to a device and a permission profile; they do not confer administrative access to the host OS.

### Permission Profiles

Every session runs under exactly one profile. The profile is enforced **server-side**, at both the Control Center API and the host; the PWA hiding a button is convenience, not the control.

| Capability | VIEWER | OPERATOR | CONTROLLER | ADMIN |
| --- | --- | --- | --- | --- |
| Read dashboard and metrics | Yes | Yes | Yes | Yes |
| View process list | Yes | Yes | Yes | Yes |
| Terminate processes | No | No | Yes | Yes |
| Browse files (vault root) | No | Yes | Yes | Yes |
| Download files | No | Yes | Yes | Yes |
| Upload / modify files | No | No | Yes | Yes |
| View desktop (streaming) | No | Yes | Yes | Yes |
| Remote input (mouse, keyboard) | No | No | Yes | Yes |
| Start / stop own sessions | Yes | Yes | Yes | Yes |
| Approve / revoke devices | No | No | No | Yes |
| Change profiles | No | No | No | Yes |
| Emergency stop | No | No | No | Yes |
| Read audit log | No | No | No | Yes |

### Vault-Root File Sandboxing

All file operations resolve inside a single configured vault root (the `TEKA_VAULT_ROOT` environment variable on the Control Center). Defenses:

- Every path is **resolved and canonicalized**, then verified to remain inside the vault root.
- `..` traversal, absolute escapes, symlink escapes, and UNC/device-path tricks are rejected before any I/O; rejected attempts are audited with severity `WARNING`.
- Certain directories are forbidden outright (see `documentation/user-guide.md`), regardless of configuration.
- Uploads are size-limited and name-sanitized; downloads stream and never touch paths outside the vault.

### Protected Process List

`core/process_manager` refuses to terminate entries on a protected list — the host's own services, the display server, the shell, and system-critical processes. Kill attempts against protected processes return an explicit refusal and are audited. The list is code, not configuration the client can alter.

### Rate Limiting

Sensitive endpoints (pairing attempts, kill, file upload, emergency stop) are rate limited per client address. Limits are deliberately modest: legitimate LAN management does not need bursts, and abuse patterns should exhaust the budget long before they succeed.

### Audit Logging

The audit log is an append-only JSON-Lines record, readable in the Control Center. Categories:

| Category | Recorded |
| --- | --- |
| `pairing` | Code generation, code expiry, pairing attempts (success and failure), QR hand-off |
| `device` | Approval, rejection, revocation, profile change |
| `session` | Session start (with profile), consent grant, stop, emergency stop |
| `file` | List, download, upload, operations — path **relative to the vault root**, size, outcome |
| `process` | Kill attempts, including refusals for protected processes |
| `security` | Rate-limit trips, traversal rejections, TLS handshake failures, emergency stop |

Entries carry severity (`INFO`, `WARNING`, `CRITICAL`), device identity, and timestamp.

**Never logged, by design:** passwords, pairing codes, session tokens, encryption keys, and file contents. The audit log proves that something happened; it never becomes a source of secrets.

### Emergency Disconnect

`POST /api/security/emergency-stop` (ADMIN profile, and always available directly on the host shell) terminates **all** active sessions, revokes in-flight tokens, releases capture and input, and disconnects every client. It cannot be blocked by an active session and is itself audited as `CRITICAL`. A visible session indicator on the host screen is removed the moment capture releases.

### Visible Session Indicators

While a desktop stream or input session is active, the host displays an on-screen indicator. There is no mode in which capture runs without the indicator. This is a hard product rule, not a UI preference: **no covert capture.**

### TLS Between Devices and the Windows Host

Device-to-host traffic is protected by TLS using a **self-signed LAN certificate** generated by `security/encryption.py`. The certificate is LAN-local by design; devices pin it on first pairing within the trusted network.

Deployment note: the sandbox Control Center preview runs **plain HTTP on localhost** for development convenience. TLS enforcement is part of the **host agent deployment** — the Windows host serves its API over HTTPS on port 8787 — and is exercised there.

## Explicit Non-Goals

These are permanent product decisions, not a to-do list:

- **No keylogging.** TEKA EYE does not record keystrokes outside an authorized, consented, visibly indicated input session, and never stores keystroke content.
- **No covert capture.** No screen, camera, or audio capture without the live consent step and the visible indicator.
- **No stealth.** No hidden processes, no silent service installation, no anti-detection, no concealment from the machine owner. The host is a visible window with a visible state.
- **No cloud.** No internet relay, no third-party servers, no telemetry, no accounts, no phone-home. All traffic stays on the LAN.
- **No persistence tricks.** Nothing survives uninstall; the portable edition exists only while launched.
- **No credential harvesting.** TEKA EYE never asks for Windows passwords and never stores OS credentials.

## Responsible Use

TEKA EYE is built for owners and administrators of their own machines: a workshop PC managed from the bench, a studio machine driven from the couch, a lab host maintained offline. Use it only on machines you own or are explicitly authorized to administer. Monitor people, including yourself, with their knowledge — the product's design makes that the path of least resistance, and you should not fight it. Unauthorized access to computer systems is illegal in most jurisdictions regardless of this software's features. The MIT license grants no exemption from that.
