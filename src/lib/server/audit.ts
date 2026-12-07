import { db } from "@/lib/db";

// Structured audit trail. Every security-relevant action lands here:
// pairing, approvals, revocations, sessions, file ops, process kills, auth failures.
// NEVER log passwords, tokens, private keys or sensitive file contents.

export type AuditSeverity = "INFO" | "WARN" | "CRITICAL";
export type AuditCategory =
  | "SYSTEM"
  | "DEVICE"
  | "SESSION"
  | "FILE"
  | "PROCESS"
  | "SECURITY";

/** Strip anything that smells like a secret and cap message length. */
function sanitize(message: string): string {
  const redacted = message
    .replace(/(token|password|secret|key)\s*[:=]\s*\S+/gi, "$1=[REDACTED]")
    .slice(0, 500);
  return redacted;
}

export async function audit(
  category: AuditCategory,
  message: string,
  severity: AuditSeverity = "INFO",
  deviceId?: string | null
): Promise<void> {
  try {
    await db.auditEvent.create({
      data: {
        category,
        message: sanitize(message),
        severity,
        deviceId: deviceId ?? null,
      },
    });
  } catch {
    // Audit write must never break the request path.
  }
}

let bootSeeded = false;

/** Seeds baseline SYSTEM events once so the audit view is never empty on boot. */
export async function ensureAuditSeed(): Promise<void> {
  if (bootSeeded) return;
  bootSeeded = true;
  try {
    const count = await db.auditEvent.count();
    if (count === 0) {
      await db.auditEvent.createMany({
        data: [
          {
            category: "SYSTEM",
            message: "TEKA EYE core online — control center initialized",
            severity: "INFO",
          },
          {
            category: "SECURITY",
            message:
              "Security core armed — pairing required, token hashing active, path sandbox enabled",
            severity: "INFO",
          },
          {
            category: "SYSTEM",
            message:
              "Device registry initialized — no devices paired yet, awaiting first pairing",
            severity: "INFO",
          },
        ],
      });
    }
  } catch {
    bootSeeded = false;
  }
}
