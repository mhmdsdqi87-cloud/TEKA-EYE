import { db } from "@/lib/db";

// Structured audit trail. Every security-relevant action lands here:
// pairing, approvals, revocations, sessions, file ops, process kills,
// auth failures, operator logins. Records carry the actor and the
// outcome so the trail can actually attribute actions.
// NEVER log passwords, tokens, private keys or sensitive file contents.

export type AuditSeverity = "INFO" | "WARN" | "CRITICAL";
export type AuditCategory =
  | "SYSTEM"
  | "DEVICE"
  | "SESSION"
  | "FILE"
  | "PROCESS"
  | "SECURITY";

export interface AuditOptions {
  actor?: string | null;
  result?: "ok" | "denied" | "error" | null;
}

/** Strip anything that smells like a secret and cap message length. */
function sanitize(message: string): string {
  const redacted = message
    .replace(/\bbearer\s+\S+/gi, "bearer=[REDACTED]")
    .replace(/(token|password|secret|key)\s*[:=]\s*\S+/gi, "$1=[REDACTED]")
    .slice(0, 500);
  return redacted;
}

export async function audit(
  category: AuditCategory,
  message: string,
  severity: AuditSeverity = "INFO",
  deviceId?: string | null,
  options?: AuditOptions
): Promise<void> {
  try {
    await db.auditEvent.create({
      data: {
        category,
        message: sanitize(message),
        severity,
        deviceId: deviceId ?? null,
        actor: options?.actor ?? null,
        result: options?.result ?? null,
      },
    });
  } catch (error) {
    // Audit failures must never break the request path, but they are
    // never silent either: security-relevant records that could not be
    // persisted are announced on stderr so operators can investigate.
    console.error(
      `[AUDIT-WRITE-FAILED] ${category}/${severity}: ${sanitize(message)}`,
      error instanceof Error ? error.message : error
    );
  }
}

let bootSeeded = false;

/**
 * Writes a single honest boot record so the audit view is never empty.
 * (Earlier versions seeded fabricated "security armed" claims — removed:
 * every audit row must reflect something that actually happened.)
 */
export async function ensureAuditSeed(): Promise<void> {
  if (bootSeeded) return;
  bootSeeded = true;
  try {
    const count = await db.auditEvent.count();
    if (count === 0) {
      await db.auditEvent.create({
        data: {
          category: "SYSTEM",
          message:
            "TEKA EYE Control Center online — operator authentication required for console access",
          severity: "INFO",
          actor: "operator-console",
          result: "ok",
        },
      });
    }
  } catch (error) {
    bootSeeded = false;
    console.error("[AUDIT] boot record could not be written", error);
  }
}
