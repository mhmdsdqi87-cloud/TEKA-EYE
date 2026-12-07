# TEKA EYE — REAL ENVIRONMENT VALIDATION

This phase answers the question the feature phases cannot: **does TEKA
EYE stay trustworthy when the real world misbehaves?** Every scenario
here drives a REAL host process (uvicorn + `host.server:app`) in an
isolated sandbox, injects genuine failures (SIGKILL, power-loss-style
file truncation, hung TCP peers, request floods, oversized uploads),
and asserts against live HTTP responses — nothing is mocked.

The product must not only *control* a machine; it must do so
**reliably, auditably, and stably**. That is what this suite proves.

## Scenario matrix

| ID | Name | What it proves |
|----|------|----------------|
| **V1** | Restart recovery | SIGKILL mid-work, then reboot on the same data dir: device registry + credentials survive, no session ghosts, audit chain survives and continues, revocation persists, **the emergency lockout survives a restart** (a kill switch that can be undone by rebooting is not a kill switch) |
| **V2** | Audit integrity after sudden termination | crash mid-write does not corrupt the chain; a power-loss-truncated tail is repaired at boot (announced, never silent) without poisoning future entries; tampering is still detected; a failed audit write is loud (`dropped_writes`), never crashes the host, and never hides |
| **V3** | TLS transport and certificate validation | the CLI cert generator works; the host serves real HTTPS; auth is still enforced over TLS; TLS 1.1 is refused; plaintext is refused; wrong-hostname and foreign certificates are rejected by a real TLS stack; a mismatched cert/key pair **refuses to boot** instead of falling back to plaintext |
| **V4** | Emergency stop under error conditions | console kill-switch produces a REAL host acknowledgement; with the host down the console reports 502 + reason (never a fake ok); with a hung host the console times out (~5s) and reports the truth; the console audit records `host NOT confirmed` critically; the persisted lockout blocks sessions after a crash; console-side revocation survives and cannot be undone |
| **V5** | Resource limits under load | telemetry p95 latency bound; concurrent traffic clean; the per-IP limiter fires under flood **and the enforcement is audited**; audit queries stay bounded; host memory stays flat; 30 MB uploads store byte-exactly while 60 MB uploads are refused **before buffering** (no OOM) |

## Running on this machine (Linux/sandbox/CI)

```bash
python3 validation/run_validation.py            # all five scenarios
python3 validation/run_validation.py --only V1 V2
TEKA_VALIDATION_CONSOLE_URL=http://127.0.0.1:3000 \
TEKA_VALIDATION_OPERATOR_PIN=739114 \
python3 validation/run_validation.py            # console-coupled checks too
```

Reports are written to `validation/report.json` (machine-readable,
CI-diffable) and `validation/report.md` (the verdict sheet). The
process exits non-zero if any check FAILED. `SKIP` is never a pass:
it records honestly that a check could not run here and must be
re-run where it can (see below).

Sandbox root: `/tmp/teka-validation` (override with
`TEKA_VALIDATION_ROOT`). Each scenario gets its own directory, port,
data dir, and vault — validation never touches a real deployment.

## Running on a REAL Windows machine

This is the definitive test: real Windows process semantics, real
NTFS, real firewall, real Defender.

```bat
cd C:\path\to\TEKA-EYE
py -3 validation\windows\check_windows_environment.py   :: prerequisites
py -3 validation\windows\run_windows_validation.py      :: V1 V2 V3 V5
py -3 validation\windows\run_windows_validation.py --console http://127.0.0.1:3000 --pin <OPERATOR PIN>
```

Notes for Windows:

* `SIGKILL` is replaced by `TerminateProcess` — the honest equivalent.
* Reports land in `validation\windows\report.json` / `report.md`.
* Allow `python.exe` in Windows Firewall for **private networks only**.
* If Defender blocks process spawns or kills, add the project folder
  to exclusions for the duration of the run.

### Manual GUI checklist (cannot be automated honestly)

1. Start the desktop host (`py -3 -m host.main`): the TEKA EYE INIT
   SEQUENCE splash plays through its six real init tasks and hands off
   to the console window.
2. Kill the process from Task Manager mid-splash and restart: the API
   comes back and the audit chain still verifies (run V1 afterwards).
3. Trigger EMERGENCY STOP from the GUI console button: every active
   session indicator drops immediately; reconnecting is blocked for
   the lockout window **even after restarting the app**.
4. Reboot Windows with the host configured to auto-start: after login
   the host returns, devices remain approved/revoked exactly as before.
5. Confirm the tray/console shows the live session list when a paired
   device opens a session, and that it clears on session end.

## What the fixes were (found by this validation phase)

* **Persistent emergency lockout** — the kill-switch lockout was
  memory-only; restarting the host cleared it. It is now persisted to
  `<data_dir>/lockout.json` (UTC epoch, atomic write) and re-armed at
  boot with an audited SECURITY warning. V1/V4 enforce it.
* **Audit boot repair** — a crash-truncated final line used to poison
  chain verification forever once new entries were appended. Boot now
  commits a complete-but-unterminated record (newline restore) or
  discards a genuinely partial one, always announced on stderr.
  V2 enforces both paths plus strict tamper detection.
* **Audited rate limiting** — the host's generic 120/10s limiter now
  writes a SECURITY event on every enforcement. V5 checks the audit.
* **Portable sources** — raw NUL/0x1F control bytes in two TypeScript
  sources replaced with proper escape sequences.
