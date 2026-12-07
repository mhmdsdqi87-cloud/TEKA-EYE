# TEKA EYE — User Guide

Task-oriented instructions for daily use. Setup steps live in `documentation/installation.md`; the security reasoning behind each rule lives in `documentation/security.md`.

## Launching

**Control Center.** Start the dev server (or your deployed instance) and open the PWA:

```bash
cd <repo-root>   # the Next.js app lives at the repository root
bun run dev        # http://localhost:3000
```

From a phone, tablet, or second PC on the same LAN, open `http://<control-center-ip>:3000`. On the host machine, localhost works.

**Windows host.** Start the host shell on the machine you want to manage:

```bash
python -m host.main
```

The host window shows connection state, pending approvals, and active sessions. The host API listens on port 8787.

## First Pairing

1. Open the Control Center on your phone.
2. On the host, generate a pairing code. It looks like `TEKA-XXXX-XXXX`, expires in **10 minutes**, and can be used **once**.
3. Scan the QR code shown by the host (the QR payload is served by `GET /api/devices/pair/qr`), or type the code manually in the pairing view.
4. The device appears on the host as **pending**. Nothing works until you approve it there.
5. On approval, the phone receives a session token (stored hashed, never in plaintext) and chooses a permission profile.

Codes expire; that is normal. Generate a fresh one instead of trying to revive a dead code.

## Approving, Rejecting, and Revoking Devices

The host device view lists every registered device with its state.

| Action | Effect | Audit entry |
| --- | --- | --- |
| **Approve** | Issues a hashed token; the device may open sessions under an assigned profile | `INFO` |
| **Reject** | Removes the pending request; the device must start over with a new code | `INFO` |
| **Revoke** | Deletes the token and immediately terminates the device's sessions | `WARNING` |

Revoke any device you did not personally pair, and revoke devices you no longer use. A revoked device cannot reconnect without a fresh code and a fresh approval.

## Reading the Dashboard

The dashboard answers "is this machine healthy right now" in one glance, refreshed every 2 seconds (configurable in settings).

| Panel | What it shows | Read it this way |
| --- | --- | --- |
| CPU | Total and per-core load | Sustained high load with idle user activity suggests a runaway process; check the monitor. |
| RAM | Memory in use vs available, swap pressure | Growing usage over hours points to a leak; shrinking available memory with heavy paging means the machine will stall. |
| Storage | Volumes, used/free space, I/O | Watch for a volume filling during file transfers; free space below ~10% degrades Windows performance. |
| Network | Throughput in/out per interface | Steady traffic while idle may be another device on the share or an active session you forgot. |
| Uptime | Time since last boot | Context for everything else: a "high load" reading means something different after 3 days than after 3 minutes. |

## System Monitor

The monitor view expands the dashboard into detail: per-core CPU history, per-process memory and CPU, disk I/O rates, and network rates per interface. Use it to answer "which process is consuming the machine" before deciding to act. Sorting by CPU or memory surfaces the offender in seconds. The polling interval is adjustable; 2 seconds is the default and the right choice while diagnosing, while 5-10 seconds is plenty for background awareness.

## Terminating a Process Safely

1. Open the process view and locate the process (sort by CPU or memory).
2. Confirm the identity — name **and** PID. Some processes share names; the PID does not lie.
3. Send the terminate command. The action is audited with the process name, PID, and outcome.
4. Re-check the monitor to confirm the resource footprint dropped.

**Protected processes.** A fixed list of system-critical entries — the host's own services, the Windows shell and display server, kernel-level system processes — cannot be terminated. Attempts return an explicit refusal and are logged as `WARNING`. This exists because killing those processes does not fix a problem; it causes one. If a protected process is misbehaving, the correct move is a planned restart of the machine, not a kill.

## File Manager

The file manager operates inside the **vault root** — one directory configured by `TEKA_VAULT_ROOT`. Supported operations:

| Operation | Notes |
| --- | --- |
| Browse | Navigate directories inside the vault; the breadcrumb never leaves the root. |
| Download | Stream a file to your device. |
| Upload | Send a file into the vault; size-limited and name-sanitized. |
| Rename / Move / Copy / Delete | In-place operations; delete requires confirmation. |
| New folder | Creates a directory inside the vault. |

**Transfers** show progress and can be cancelled. Large transfers run as tracked jobs; do not start a second identical transfer while one is in flight. After copying files out, remove them from the vault if they should not persist on the host.

**Why some directories are forbidden.** Every path is resolved and verified to stay inside the vault root; traversal attempts (`..`, absolute escapes, symlink escapes) are rejected and audited. Certain system directories are additionally forbidden outright. This is deliberate: the file manager is a transfer surface, not a remote shell over the filesystem. Files you want to move go through the vault; the operating system stays out of reach. If you need a file from elsewhere on the host, move it into the vault on the host first.

## Active Sessions and Emergency Disconnect

The sessions view lists every open session: device, profile, started-at, and what the session is doing (viewing, input, files). Stop an individual session with its stop action; capture and input release immediately.

**Emergency disconnect** (ADMIN, and always available on the host shell) terminates all sessions at once and disconnects every client. Use it when you lose track of what is connected and want certainty. It is audited as `CRITICAL` and the host's session indicator clears the moment capture releases. When in doubt, emergency-stop and re-pair — the cost is a minute, the benefit is certainty.

## Reading the Audit Log

The audit view is a filterable timeline of everything that changed authorization or touched resources. Each entry carries a timestamp, device, category, and severity.

| Severity | Meaning | Typical entries |
| --- | --- | --- |
| `INFO` | Routine, expected events | Pairing code generated, device approved, session started, file downloaded |
| `WARNING` | Suspicious or refused-but-safe events | Traversal attempt rejected, kill refused for a protected process, rate limit tripped, device revoked |
| `CRITICAL` | Emergency actions and hard failures | Emergency stop executed, TLS handshake failures from an unknown address |

Read it weekly even when nothing seems wrong. A short scan for `WARNING` and `CRITICAL` entries answers whether anyone has been probing the network. What the log never contains: passwords, pairing codes, tokens, keys, or file contents — it proves events happened without becoming a secret store.

## Permission Profiles

Profiles bound what a device may do, enforced server-side regardless of what the client UI shows.

| Profile | Intended for | Can |
| --- | --- | --- |
| `VIEWER` | Read-only awareness | Dashboard, metrics, process list |
| `OPERATOR` | Supervision and file pull | Everything in VIEWER, plus desktop viewing, file browse and download |
| `CONTROLLER` | Full hands-on control | Everything in OPERATOR, plus remote input, process kill, file upload and modification |
| `ADMIN` | The machine owner | Everything in CONTROLLER, plus device approval/revocation, profile changes, audit log, emergency stop |

Assign the lowest profile that does the job. A phone used to glance at a render box wants `VIEWER` or `OPERATOR`, not `ADMIN`.

## Desktop Viewer and Input Control

**Requires the Windows host agent.** Desktop streaming and remote input are delivered through the Windows capture agent on the host; on hosts without the agent active, these features are labeled unavailable in the UI and return an explicit "capture agent unavailable" state. The capture and input modules exist in the repository as real code scaffolding and core modules, gated behind that agent.

The flow, every time, no exceptions:

1. Start a desktop session from the PWA under a profile that permits it (OPERATOR for view, CONTROLLER for input).
2. The host shows a **consent prompt**. The operator on the host must accept.
3. On acceptance, a **visible on-screen indicator** appears on the host for the session's entire duration. There is no mode in which capture runs without it.
4. CONTROLLER sessions may inject mouse and keyboard events, validated against the profile and the focused window.
5. Stop the session from the PWA or the host. The indicator clears and capture releases.

If the consent prompt is declined, the session never starts, and the attempt is audited.

## FAQ

**Does TEKA EYE work without internet?**
Yes. Discovery, pairing, streaming, and file transfer all run on the local network. Internet is never required at any point.

**Where do my files go during a transfer?**
Through the vault root. Downloads land on your client device; uploads land inside `TEKA_VAULT_ROOT` on the host. Nothing is stored anywhere else.

**Why can't I browse the whole disk?**
By design. The vault sandbox is what makes a file-transfer surface safe on a shared network. Move files into the vault on the host when you need them.

**Can a device pair itself silently?**
No. Pairing requires a code generated in the open and an explicit approval on the host. Both events are audited.

**What happens when a pairing code expires?**
Nothing dramatic: the code dies, the audit log records the expiry, and you generate a new one.

**How do I cut off everything immediately?**
Emergency stop — from the ADMIN view in the PWA or directly on the host shell. All sessions terminate, all clients disconnect, and the action is logged as `CRITICAL`.

**Is my screen being watched without my knowledge?**
No. Desktop capture requires a consent prompt and shows a visible indicator for the entire session. If the indicator is off, the screen is not being streamed. This is enforced by the product, not by good intentions.

**Why does desktop viewing say "requires the Windows host agent"?**
The capture agent is the component that actually reads the screen and injects input on Windows. The Control Center and host shell are delivered; the streaming path activates when the agent runs on the host. Until then, the UI reports the feature as unavailable rather than pretending.

**Does TEKA EYE log my keystrokes?**
No. Keylogging is an explicit non-goal. Input injection happens only inside an authorized, consented, visibly indicated session, and keystroke content is never stored.

**What do I do when I lose a phone that was paired?**
Revoke it from the host device view. The token is deleted and its sessions terminate. The device cannot reconnect without a fresh code and approval.
