# TEKA EYE — Security Model

TEKA EYE grants real power over a real machine: file transfer, process termination, and (in a consented session) desktop access and input control. The security model is built on four principles: **explicit consent, least privilege, visible control, and full accountability**. Nothing is hidden from the machine owner; nothing runs without authorization; everything authorized is recorded.

This document describes what is **actually implemented** in v0.2 — each claim below is backed by code and by the automated test suites (`tests/security/`, `tests/node/`).

## Threat Model

TEKA EYE operates exclusively on a local network. The adversaries the model accounts for:

| Adversary | Position | Capability | Primary defense |
| --- | --- | --- | --- |
| Rogue device on the Wi-Fi | Any device on the same LAN | Can reach the host API (8787) and Control Center (3000) | Pairing codes with TTL, approval gate, capability authorization, rate limiting; operator PIN on the console |
| Drive-by web page (CSRF / DNS rebinding) | A website the operator visits in a browser | Fires blind POSTs at `localhost` endpoints | Origin guard on every mutating route (both sides); strict Host-header allow-list on the host in loopback mode; SameSite=Strict operator cookie |
| Eavesdropper on the LAN | Passive listener on the same subnet | Can observe unencrypted traffic | TLS is opt-in (`TEKA_EYE_TLS_CERT/KEY` + hardened proxy in `deploy/caddy.production`); loopback-only default keeps the plaintext surface local |
| Stolen or borrowed device | A previously paired device outside the owner's control | Holds a device token | Revocation destroys the token hash and kills live sessions immediately; emergency stop burns pairing codes and engages a reconnect lockout |
| Malicious client after pairing | A paired device attempting actions beyond its profile | Tries to escalate, kill protected processes, escape the vault | Server-side capability enforcement (`security/permissions.py`), no client-controllable profile/override fields, realpath vault sandbox, protected process list, audit trail |
| Curious insider | Someone with brief physical access to the host | Attempts silent setup or concealment | Session list on the console, capture indicator, GUI approval, audit chain, no-stealth design |

Out of scope: internet-facing attacks (there is no internet-facing surface), physical hardware attacks, and attacks on the operating system itself.

## Controls

### Operator Console Authentication (Control Center)

The Control Center is an **operator console**, not a public page. Every privileged API route requires an authenticated operator session:

- First run: the console asks for an operator PIN (minimum 6 characters), stored **only as scrypt(pin, salt)**.
- Sessions are HttpOnly, SameSite=Strict cookies backed by SHA-256-hashed tokens with an **8-hour TTL**.
- Wrong-PIN attempts are rate-limited (10/min) and audited.
- A cross-site Origin guard rejects browser-initiated mutations on every route, including the credential endpoint itself.

### Pairing Codes

Pairing uses human-readable codes in the form `TEKA-XXXX-XXXX` (a shared unambiguous alphabet — no `0/O/1/I/L` — identical on the host and the Control Center). Properties:

- **10-minute TTL** — an unused code expires 10 minutes after generation.
- **Single use, atomically** — the burn is a conditional database update; two concurrent claims of the same code cannot both succeed (the previous check-then-act race is fixed and regression-tested).
- **QR hand-off** — `GET /api/devices/pair/qr` (operator-gated) renders the code as a QR payload; the QR carries the code only, never tokens.
- **Rate limiting** — failed claims are throttled per address and audited.
- **The code is the bootstrap credential** — the claim endpoint is the only unauthenticated route by design, and every attempt (success or refusal) lands in the audit log.

### Host Approval Requirement

A code alone never grants access. Every new device sits in **pending** until the operator approves it with an explicit profile. The approval state machine is enforced server-side:

- Only **pending** devices can be approved; rejected pairing requests are deleted.
- **Revoked devices can never be resurrected through approval** — re-approval returns `409` and the device must re-pair with a fresh code.
- No approval, no token, no session — there is no bypass (covered by `tests/security/test_host_authorization.py`).

### Hashed Session Tokens

Session and device tokens are the credentials of paired devices:

- Tokens are **hashed with SHA-256** before storage; the registry never holds a plaintext token.
- Comparison is **constant-time** (`hmac.compare_digest` / `crypto.timingSafeEqual`).
- **Revocation destroys the stored token hash** and terminates the device's live sessions immediately — the credential cannot be resurrected by a status flip.
- Device tokens currently do not expire; sessions do (1 hour, server-enforced on both sides).

### Capability Authorization (both components)

Authentication answers *who you are*; authorization answers *what you may do*. The capability matrix lives in one place per component — `security/permissions.py` on the host, `profileAllowsKind` in the Control Center session route — and is enforced server-side. The wire format carries **no** profile field: a client cannot choose or escalate its own privileges (verified by tests that send `profile: "ADMIN"` and `allow_protected: true` — the server refuses the fields outright).

| Capability | VIEWER | OPERATOR | CONTROLLER | ADMIN |
| --- | --- | --- | --- | --- |
| Read metrics | Yes | Yes | Yes | Yes |
| View process list | Yes | Yes | Yes | Yes |
| Terminate (non-protected) processes | No | Yes | Yes | Yes |
| File vault read | No | Yes | Yes | Yes |
| File vault write (upload/mkdir/rename/delete) | No | Yes | Yes | Yes |
| Desktop view (consent-gated) | No | No | Yes | Yes |
| Remote input (consent-gated) | No | No | Yes | Yes |
| Stop other devices' sessions | No | No | No | Yes |
| Pairing codes / approve / revoke | No | No | No | Yes |
| Read audit trail / verify chain | No | No | No | Yes |
| Emergency stop | No | No | No | Yes |

The physical host operator's identity is carried by the **local IPC secret**, not by the socket peer address. Loopback is a network address, not a human: any co-located reverse proxy or service can produce requests that appear to come from `127.0.0.1`. The host therefore refuses unauthenticated loopback calls exactly like LAN calls, and grants full operator capabilities only to callers presenting the shared secret (`TEKA_EYE_LOCAL_IPC_SECRET`, or the auto-generated `<data_dir>/local_ipc_secret` file with owner-only permissions). Co-located first-party components — the Control Center and the desktop app — read that secret; every other local process is unauthenticated until the owner grants it a credential.

> On the Control Center, the *operator console* (PIN holder) performs administration; *devices* perform within their profile. The matrix above applies to devices on the host API.

### Vault-Root File Sandboxing

All file operations resolve inside configured vault roots (`TEKA_VAULT_ROOT` on the Control Center, `TEKA_EYE_VAULT_ROOTS` on the host). Defenses, identical in spirit on both sides:

- Path segments are validated (`..` rejected; encoded traversal variants rejected).
- The target (or its nearest existing ancestor) is resolved through the OS **realpath** — a symlink planted inside the vault that points outside it is rejected before any I/O (`tests/node/vault-security.test.ts`, `tests/security/test_path_traversal.py`).
- Unsafe leaf names are rejected: Windows reserved device names (`CON`, `NUL`, `COM1`…), control characters, quotes, trailing dots/spaces.
- Uploads are size-limited (50 MB), refused at the Content-Length header before buffering, and written **exclusively** — an existing file is never silently overwritten (`409 CONFLICT`).
- Downloads stream (never whole-file in memory) with a sanitized `Content-Disposition`.
- Rejected attempts are audited with severity `WARN`.

### Protected Process List

`core/process_manager.py` and `src/lib/server/processes.ts` refuse to terminate protected processes — kernel/system processes, the display server, the shell, remote-session services. The list is **server-owned code**: the kill API accepts no override parameter (`allow_protected` was removed from the wire format in v0.2), so a remote caller cannot weaken it. Kill attempts against protected targets return an explicit refusal and are audited as `WARN`. Unreadable processes are treated as protected (fail-safe).

### Rate Limiting

Sensitive endpoints (pairing, kill, uploads, emergency stop, operator login) are rate limited. On the host it is per-socket-address; on the Control Center, client-supplied forwarding headers are trusted **only** behind the hardened proxy (`TEKA_CC_TRUST_PROXY=1`), otherwise all direct callers share one untrusted bucket — header spoofing buys nothing — with an additional global per-route ceiling.

### Audit Logging

The host audit log is an **append-only, hash-chained JSON-Lines** file: every entry carries `prev_hash` and `entry_hash` (SHA-256 over the canonical entry), so any later modification or deletion breaks the chain. Integrity is verifiable live via `GET /api/audit/verify` (host, ADMIN) or `verify_chain()` in `security/audit_log.py`.

- Entries carry timestamp, category, severity, device id, **actor**, **operation**, and **result** (`ok`/`denied`/`error`) — refusals are audited, not just successes.
- The file rotates at 5 MB (`audit.log.1` … `audit.log.5`); queries read a bounded tail, never the whole file.
- A failed write is **never silent**: it is announced on stderr, counted, and reflected in the chain-verdict (`valid: false`).
- The Control Center keeps its own audit table (Prisma) with actor/result columns and honest boot records only — fabricated "security armed" seed events were removed in v0.2.

**Never logged, by design:** passwords, pairing codes, session tokens, encryption keys, and file contents (credential-shaped substrings are redacted before storage).

### Emergency Stop

`POST /api/security/emergency-stop` requires the `security.emergency` capability (ADMIN device or the operator console). On the host it terminates **all** active sessions, releases capture and input, **burns every live pairing code**, and engages a **60-second reconnect lockout** — the same credentials cannot immediately re-establish. The Control Center kill switch additionally calls the real host API (5-second timeout) and reports the host acknowledgement **separately** from local cleanup: without host confirmation the response is `502 HOST_UNREACHABLE`, never a false "all clear". Every invocation is audited as `CRITICAL`.

### Visible Session Indicators

The host console shows a live **SESSIONS** count and list (updated thread-safely from the server) and a **CAPTURE** state indicator. Capture and input engines re-validate the session on every frame and every dispatched event — a stopped, expired, or revoked session loses capture/input instantly. No capture runs without a live, audited session. **No covert capture.**

### TLS

TLS is **opt-in and explicit**, not silently assumed:

- Host API: set `TEKA_EYE_TLS_CERT` + `TEKA_EYE_TLS_KEY` (generate the pair with `python -m security.encryption --generate-cert`; TLS 1.2+ enforced).
- Control Center: terminate TLS at the hardened proxy (`deploy/caddy.production`), which also sets the trusted `X-Real-IP`.

Loopback-only (the default) requires no TLS because the plaintext surface never leaves the machine. Deploying to the LAN without TLS is a documented, deliberate decision the operator makes — and it is stated here plainly rather than hidden behind a security badge.

## Explicit Non-Goals

These are permanent product decisions, not a to-do list:

- **No keylogging.** TEKA EYE does not record keystrokes outside an authorized, consented, visibly indicated input session, and never stores keystroke content.
- **No covert capture.** No screen, camera, or audio capture without the live consent step and the visible indicator.
- **No stealth.** No hidden processes, no silent service installation, no anti-detection, no concealment from the machine owner. The host is a visible window with a visible state.
- **No cloud.** No internet relay, no third-party servers, no telemetry, no accounts, no phone-home. All traffic stays on the LAN.
- **No persistence tricks.** Nothing survives uninstall; the portable edition exists only while launched.
- **No credential harvesting.** TEKA EYE never asks for Windows passwords and never stores OS credentials.

## Known Limitations (honesty section)

- The two registries (Control Center SQLite, host `devices.json`) remain separate stores in v0.2; the Control Center proxies the kill switch to the host, but full registry unification is planned for 0.2.x. Revocation on the host and on the console are enforced independently on their own surfaces.
- Desktop streaming / remote input endpoints exist as consent-gated modules but are not yet exposed over the network (planned for 0.3 with explicit consent flow and per-frame authorization).
- Device tokens do not yet carry an expiry; revocation and the kill switch are the current life-cycle controls.

## Responsible Use

TEKA EYE is built for owners and administrators of their own machines: a workshop PC managed from the bench, a studio machine driven from the couch, a lab host maintained offline. Use it only on machines you own or are explicitly authorized to administer. Monitor people, including yourself, with their knowledge — the product's design makes that the path of least resistance, and you should not fight it. Unauthorized access to computer systems is illegal in most jurisdictions regardless of this software's features. The MIT license grants no exemption from that.
