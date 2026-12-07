# TEKA EYE — Mobile Experience

There are **no separate native apps in v1**. The mobile experience is served by the Control Center itself: the repository root (Control Center) ships one codebase (Next.js 16 + TypeScript) that renders a responsive, touch-first PWA on phones and tablets — portrait and landscape — and the same codebase serves desktop browsers. One surface, one contract, no duplicated clients.

## How the Mobile Experience Works

| Aspect | Behavior |
| --- | --- |
| Codebase | Identical to the Control Center (the repository root (Control Center)); nothing forks for mobile. |
| Responsive layout | Every view (dashboard, monitor, processes, files, pairing, audit) adapts to phone-sized viewports; primary flows are designed to complete one-handed. |
| Orientation | Portrait and landscape both supported; layouts reflow rather than scroll sideways. |
| Installation | Open the PWA URL on the phone and add it to the home screen; it runs as a standalone PWA with its own icon, no app store. |
| Networking | Same LAN as the host; the PWA talks to the local API (`/api/*`) directly. No internet dependency. |
| Security | Same pairing, token, profile, and audit rules as any other client — a phone is not a trusted device just because it is small. |

## PWA Assets

The manifest, icons, and service-worker configuration are planned under `public (repo root)/` and ship with the Control Center build rather than in this folder. Status:

- Manifest and app icons: **planned** under `public (repo root)/` (part of milestone M4 packaging polish).
- Install prompt and standalone display mode: handled by the Next.js metadata configuration.
- Offline behavior: intentionally minimal — the PWA is a network client for a LAN host; a cached shell without the host API is of no use. The shell may render offline, but live data requires the host.

## Purpose of This Folder

This directory holds PWA-specific notes: mobile interaction decisions, viewport and orientation conventions, testing checklists for real devices, and notes on how pairing QR hand-off is designed to work from a phone camera. Implementation code lives in the repository root (Control Center); this folder documents the mobile-specific reasoning that should not be buried in source comments.

## Device Testing Notes

- Verify pairing end to end on Android Chrome and iOS Safari; both must complete QR and manual-code flows.
- Confirm touch targets on the process-kill and file-delete confirmations — destructive actions must never be accidental taps.
- Check the emergency-stop action is reachable within one navigation from anywhere in the PWA on a phone viewport.
- Validate that polling pauses when the tab is hidden so a pocketed phone does not chatter on the LAN.
