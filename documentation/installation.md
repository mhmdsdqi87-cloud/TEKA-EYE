# TEKA EYE — Installation Guide

This guide covers three installations: the **Control Center** (operator console PWA + local API), the **Windows host**, and the **portable USB edition**. Everything runs on your local network; no internet connection is required at runtime.

> **Security model in one line:** the Control Center is an *operator console* — after first launch you choose an operator PIN and every privileged action requires it. Devices pair with single-use codes and are approved into least-privilege profiles by the host operator.

## Prerequisites

| Component | Requirement | Notes |
| --- | --- | --- |
| Control Center | Bun (latest) or Node.js 20+ | Bun is the primary toolchain; Node works for install and dev. |
| Control Center | Prisma + SQLite | Local registry (devices, pairing codes, sessions, audit, operator credential). |
| Windows host | Python 3.12+ on Windows 10/11 | 64-bit recommended; `requirements.txt` pins tested versions. |
| Network | Same LAN (Wi-Fi or Ethernet) | Client and host must share the subnet; client isolation must be disabled on the router for phone pairing. |
| Firewall | TCP 8787 (host API), UDP 47880 (discovery, LAN mode only) | See the firewall section below. |

---

## 1. Control Center Setup

The Control Center is a Next.js 16 + TypeScript PWA with a local REST API under `/api/*` and a Prisma + SQLite registry. It lives at the **repository root** (there is no separate `control-center/` folder).

### Install and Run

```bash
cp .env.example .env      # adjust if needed; .env is git-ignored
bun install               # or: npm install
bun run db:deploy         # apply the committed Prisma migrations (fresh DBs included)
bun run dev               # or: npm run dev
```

Open **http://localhost:3000**. On first launch the console asks you to **create the operator PIN** (minimum 6 characters). The PIN is stored only as a scrypt hash in the local database; sessions expire after 8 hours.

> For development `bun run db:push` also works, but production/updates should always use `bun run db:deploy` (`prisma migrate deploy`) — it never drops data silently.

### Environment Variables (Control Center)

| Variable | Purpose | Default |
| --- | --- | --- |
| `DATABASE_URL` | Prisma/SQLite registry location. | `file:./db/custom.db` |
| `TEKA_VAULT_ROOT` | Absolute path of the sandboxed file-vault root. Every file operation resolves inside this directory only — symlinks that escape it are rejected. | `<project root>/teka-vault` |
| `TEKA_EYE_HOST_URL` | Where the kill switch finds the real Python host. | `http://127.0.0.1:8787` |
| `TEKA_EYE_HOST_TOKEN` | Optional bearer token when the console runs on a different machine than the host. | unset (loopback co-deployment) |
| `TEKA_CC_TRUST_PROXY` | Set to `1` ONLY behind `deploy/caddy.production` (which sets `X-Real-IP` itself); otherwise rate limits treat every caller as one untrusted bucket rather than trusting spoofable headers. | unset |

### Production Notes

- Bind the console to loopback and expose it through the hardened proxy in `deploy/caddy.production` (TLS + fixed upstreams). The development `Caddyfile` at the repo root is a cloud-sandbox artifact and **must never be exposed to a LAN**.
- The SQLite registry lives in the project's `db/` directory (`db/*.db`); back it up alongside the vault if you migrate machines.

---

## 2. Windows Host Setup

The host is a PySide6 shell plus a FastAPI local server listening on **port 8787**.

### Install and Run

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m host.main
```

The host runs the **INIT SEQUENCE** (a ~20 second cinematic boot with real initialization tasks; `ESC` skips, `M` toggles sound), then opens the dark/gold console. The API serves on **http://127.0.0.1:8787** — loopback-only by default.

### LAN Mode (explicit opt-in)

LAN exposure is off by default. To let paired devices reach the host API over the network, set environment variables before launching:

| Variable | Purpose | Default |
| --- | --- | --- |
| `TEKA_EYE_BIND` | Interface address to bind. | `127.0.0.1` |
| `TEKA_EYE_ALLOW_LAN` | Must be `1` for any non-loopback bind (enforced). | `0` |
| `TEKA_EYE_PORT` | API port. | `8787` |
| `TEKA_EYE_TLS_CERT` / `TEKA_EYE_TLS_KEY` | PEM certificate + key; when both are set the API serves HTTPS. | unset (HTTP) |
| `TEKA_EYE_VAULT_ROOTS` | Host-side vault roots (path-separated list). | `~/TekaEyeVault` |
| `TEKA_EYE_DATA_DIR` / `TEKA_EYE_LOG_DIR` | Where `devices.json`, `audit.log` and `host.log` live. | `~/.teka_eye/{data,logs}` |
| `TEKA_EYE_PAIRING_TTL` / `TEKA_EYE_SESSION_TTL` | Pairing-code / session lifetimes in seconds. | `600` / `3600` |

```powershell
$env:TEKA_EYE_ALLOW_LAN="1"; $env:TEKA_EYE_BIND="0.0.0.0"; python -m host.main
```

> **Plaintext warning:** without TLS certificates, LAN mode carries bearer tokens over plain HTTP. For real LAN deployments generate a certificate (next section) and set both TLS variables.

### Optional: TLS Certificate

Generate a self-signed LAN certificate (real CLI in v0.2):

```bash
python -m security.encryption --generate-cert
```

This writes `teka-eye-cert.pem` and `teka-eye-key.pem` (key chmod 0600 where honored) under `~/.teka_eye/tls`, then point `TEKA_EYE_TLS_CERT`/`TEKA_EYE_TLS_KEY` at them. The certificate includes `teka-eye.local` and `127.0.0.1` in its SANs.

### Firewall Rules

LAN clients cannot reach the host until Windows Firewall allows it. From an elevated PowerShell:

```powershell
New-NetFirewallRule -DisplayName "TEKA EYE Host API" -Direction Inbound -Protocol TCP -LocalPort 8787 -Action Allow -Profile Private
New-NetFirewallRule -DisplayName "TEKA EYE Discovery" -Direction Inbound -Protocol UDP -LocalPort 47880 -Action Allow -Profile Private
```

Restrict the rules to the **Private** profile. Never allow these ports on the Public profile.

---

## 3. Pairing a Device

1. Ensure the device is on the same LAN as the host.
2. In the **host console** (or the Control Center, when it is co-deployed and operator-authenticated), issue a pairing code — it takes the form `TEKA-XXXX-XXXX`, expires in 10 minutes, and is single-use.
3. On the phone, claim the code through the pairing flow (`POST /api/devices/pair/claim` on the Control Center, or the equivalent host endpoint). The code **is** the credential for this step.
4. The device appears as **pending**. The operator approves it with a profile:
   - `VIEWER` — read-only telemetry
   - `OPERATOR` — + file vault read/write, process termination
   - `CONTROLLER` — + desktop view / input control (consent-gated)
   - `ADMIN` — + device administration, audit access, kill switch
5. The device receives its session token (stored only as a SHA-256 hash) and can now open sessions **within its profile**. Sessions expire after one hour.

Revoking a device destroys its token hash, kills its live sessions immediately, and cannot be undone — the device must re-pair.

---

## 4. Portable USB Edition

The packaging scripts build a self-contained Windows edition that runs from a USB drive with no installation.

### Build

```bat
packaging\build_windows.bat
```

The script drives PyInstaller in **one-dir** mode and assembles the final layout:

```text
TEKA_EYE_USB/
    TEKA_EYE.exe          Windows host launcher (PySide6 windowed build)
    _internal/            frozen support files (PyInstaller one-dir layout)
    assets/               logo and INIT SEQUENCE audio
    documentation/        the documentation suite
    config/               operator notes (created empty)
    logs/                 runtime logs (created on first run)
```

### Data Location (important)

By default the host writes `devices.json`, `audit.log` and `host.log` under **`%USERPROFILE%\.teka_eye\`** — the machine's home directory, **not** the USB drive. To keep everything on the drive, set environment variables in the launcher shortcut:

```bat
set TEKA_EYE_DATA_DIR=%~d0\TEKA_EYE_USB\data
set TEKA_EYE_LOG_DIR=%~d0\TEKA_EYE_USB\logs
```

### Rules of Use

- **Manual launch only.** Double-click `TEKA_EYE.exe`. There is **no autorun**: modern Windows ignores autorun.inf from USB by default, and TEKA EYE does not attempt to bypass that.
- **Safe removal.** Close the host window (or press emergency stop) before ejecting. Wait for any in-flight file transfer to finish, then use the OS "safely remove hardware" flow. Removing the drive mid-write corrupts the registry database.
- Copy the whole `TEKA_EYE_USB/` tree when moving it; the layout is self-contained but not designed for partial copies.

---

## 5. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Console shows the PIN gate immediately | Operator credential already configured | Enter your PIN. Forgot it? Stop the console, delete the `OperatorAuth`/`OperatorSession` rows in `db/custom.db` (or the DB file itself), and run setup again. |
| Emergency stop reports `HOST_UNREACHABLE` | The Python host is not running, or `TEKA_EYE_HOST_URL` is wrong | Start the host (`python -m host.main`) or fix the URL; local teardown still applied and the CRITICAL event is audited. |
| Console actions return `401 UNAUTHENTICATED` | Operator session expired (8h) or cookie blocked | Log in again through the gate; do not block cookies for the console origin. |
| `503 OPERATOR_SETUP_REQUIRED` from API calls | Operator PIN not created yet | Complete the first-run setup screen. |
| Device not discovered | LAN mode off; AP/client isolation on the router; UDP 47880 blocked | Set `TEKA_EYE_ALLOW_LAN=1` + bind address on the host; disable AP isolation; add the UDP firewall rule. |
| Pairing rejected repeatedly | Rate limiter tripped by failed attempts; code expired | Wait for the throttle window; issue a fresh code (10-minute TTL, single use). |
| File upload returns `409 CONFLICT` | A file with that name already exists | The vault never silently overwrites — rename or delete the existing file first. |
| File operation returns `403 PATH_FORBIDDEN` | Target outside the vault, symlink escape, or unsafe name | Keep targets inside `TEKA_VAULT_ROOT`; avoid reserved device names (`CON`, `NUL`, ...). |
| Port 3000 already in use | Another dev server running | Stop the other server or run on an alternate port; update any saved PWA URL. |
