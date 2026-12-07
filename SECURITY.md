# Security Policy — TEKA EYE

TEKA EYE is a security product first. If you find a vulnerability, we want
to hear about it — and we will not be defensive about it.

## Supported versions

| Version | Status | Security fixes |
| ------- | ------ | -------------- |
| 0.2.x   | active development | yes |
| < 0.2   | unsupported | no |

## Reporting a vulnerability

**Do not open a public GitHub issue for security bugs.**

1. Use GitHub's **Private vulnerability reporting** (Security tab →
   "Report a vulnerability"), or
2. Email the maintainer listed on the repository profile with the
   `[TEKA EYE]` prefix in the subject.

Please include: affected component (host / control center / splash), a
minimal reproduction, and your assessment of impact. You will get an
acknowledgement within 7 days and a fix-or-mitigation plan within 30 days.
We credit reporters in the changelog unless they prefer anonymity.

## In-scope targets

- `host/` — FastAPI control plane: authentication, capability
  authorization, session lifecycle, emergency stop
- `core/` — consent-gated capture/input, process manager, file vault
- `security/` — token hashing, pairing, audit chain
- `src/app/api/**` + `src/lib/server/**` — Control Center API
- `packaging/` — Windows bundle

## Out of scope

- Attacks that require physical access to an unlocked operator console
  (the loopback operator identity is authenticated by *presence at the
  machine* — that is the design, not a bug)
- The sandbox `Caddyfile` at the repository root (dev-preview gateway;
  production deployments must use `deploy/caddy.production`)
- Social engineering of the machine owner

## Security architecture in one paragraph

Authentication and authorization are separate layers: loopback callers
are the physical operator (full capabilities); LAN devices pair with
single-use codes, are approved by the operator into a least-privilege
profile (VIEWER/OPERATOR/CONTROLLER/ADMIN), and every privileged endpoint
checks a capability derived server-side. Clients cannot self-select
profiles, override the protected-process list, or keep sessions alive
after revocation — revocation destroys the token hash and kills live
sessions. The audit trail is a hash-chained JSONL log whose integrity can
be verified live (`GET /api/audit/verify` on the host, `verify_chain()`
in `security/audit_log.py`).

## Hard rules of this codebase

1. Never trust client-supplied authorization data (`profile`,
   `allow_protected`, roles) — the server decides.
2. Never store raw tokens — SHA-256 hashes only, constant-time compares.
3. Never log keystroke contents, clipboard data, or file contents.
4. Capture and input injection run only inside explicit consented
   sessions and re-validate the session on every frame/event; stopping a
   session releases both immediately.
5. Audit writes that fail must be loud, never silent.
