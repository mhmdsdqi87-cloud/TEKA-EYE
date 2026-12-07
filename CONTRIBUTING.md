# Contributing to TEKA EYE

Thanks for wanting to make TEKA EYE better. This project has a strict
engineering culture: **security first, correctness second, polish third**.

## Ground rules

1. **Inspect before editing.** Read the surrounding code; never assume a
   file's contents from its name.
2. **No security regressions.** If a change weakens authentication,
   authorization, audit coverage, or consent gating, it will be rejected
   — even if it makes a test pass.
3. **No fake functionality.** Every status the UI shows must come from a
   real backend check. Simulated progress bars for *real* work are fine;
   fabricated data is not.
4. **Small, reviewable changes.** One logical change per PR.
5. **Run the checks locally before pushing** (see below).

## Development setup

### Control Center (Next.js 16)

```bash
cp .env.example .env          # then adjust if needed
bun install
bun run db:deploy             # apply committed Prisma migrations
bun run dev                   # http://localhost:3000
```

### Python host (Windows)

```bash
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python -m host.main           # runs the INIT SEQUENCE, then the console
```

### Checks every PR must pass

```bash
# Python
python -m compileall -q security core host desktop shared network
python -m pytest tests/ -q

# TypeScript
bun run typecheck             # tsc --noEmit
bun run lint                  # eslint
bun test tests/node/
```

CI runs the same matrix on every push and PR — a red CI blocks merging.

## Project structure

```
host/        FastAPI control plane (port 8787) + entrypoint
core/        system monitor, process manager, file vault, capture, input
security/    authn/authz, pairing, device registry, audit chain, TLS
network/     UDP LAN discovery, (experimental) signaling
desktop/     PySide6 console + cinematic INIT SEQUENCE splash
src/         Next.js 16 Control Center (PWA)
shared/      API models shared by host endpoints
tests/       python tests + bun (node) tests
packaging/   PyInstaller spec + Windows build script
deploy/      hardened production proxy config
```

## Live end-to-end verification

Beyond unit/security tests, the repository ships a live harness that boots
the real host agent and drives the whole operator journey over HTTP
(pairing, approval, remote telemetry, real process termination, vault
operations, least-privilege denials, audit tamper detection and the
verified emergency stop):

```bash
python3 scripts/verify_e2e_virtual_system.py
```

Exit code 0 means every check passed. The harness uses an isolated data
directory under `/tmp/teka-e2e` and cleans up after itself. Run it before
any release and after any change to `host/`, `security/` or `core/`.
Notes: the harness exercises the API surface (it does not open the PySide6
desktop window), and it defaults to the machine's LAN address — set
`E2E_HOST_LAN_URL` when that differs.

## Commit style

`type(scope): summary` — e.g. `feat(host): session-bound capture lifecycle`,
`fix(console): atomic pairing claim`. Security fixes must describe the
attack they close.

## Reporting bugs

Open a GitHub issue with: what you did, what you expected, what happened,
and the relevant log lines (`~/.teka_eye/logs/host.log` for the host).
**Security vulnerabilities go through SECURITY.md, not issues.**
