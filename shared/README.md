# TEKA EYE — Shared Schemas

This directory holds the contract layer between the two TEKA EYE components: Pydantic schemas and models (`shared/models.py`) that define every payload exchanged over the local network.

## Why This Exists

TEKA EYE has two implementations of the same protocol: the Windows host (Python, FastAPI) produces payloads, and the Control Center (TypeScript, Next.js) consumes them — and sometimes produces them back. If each side defines its own shapes independently, they drift silently: a renamed field, a changed enum, a loosened type. Drift in a security-sensitive protocol (pairing, tokens, session control) is not a cosmetic bug; it is a failure mode.

The rule is simple: **every cross-component payload is defined once, here, as a Pydantic model, and mirrored by the corresponding TypeScript type in the Control Center.** Both sides validate against the contract and fail fast when it changes.

## What Lives Here

| Area | Models |
| --- | --- |
| Discovery | UDP beacon announcements, host identity, capability flags |
| Pairing | Pairing code issuance, pending-device state, approval and rejection results |
| Sessions | Session descriptors, permission profiles (VIEWER / OPERATOR / CONTROLLER / ADMIN), consent requests, session lifecycle events |
| Metrics | CPU, memory, storage, network, uptime snapshots |
| Files | Directory listings, file operations, transfer progress, vault-root errors |
| Processes | Process entries, kill requests and results, protected-list refusals |
| Audit | Audit event envelopes (category, severity, timestamp, device) |

## Conventions

- Models are **frozen and explicit**: required fields are required, enums are enums, and there are no catch-all `dict` payloads across the wire.
- Schemas are additive-first: prefer adding optional fields over changing existing ones, so an older Control Center still talks to a newer host within a release window.
- Timestamps are UTC, serialized as ISO 8601.
- Nothing in this folder imports from `host/`, `core/`, `desktop/`, or the Control Center — it must remain dependency-light so both sides can consume it cleanly.

## Keeping the Two Sides Compatible

When a payload changes:

1. Update the Pydantic model in `shared/models.py`.
2. Update the mirrored TypeScript type in the repository root (Control Center) in the same change.
3. Update or extend the pytest contract tests in `tests/` so both sides are pinned to the new shape.
4. Note the change in the API contract table in `documentation/architecture.md` if the endpoint surface itself changed.

A mismatch between `shared/models.py` and the TypeScript types is treated as a build failure, not a runtime surprise.
