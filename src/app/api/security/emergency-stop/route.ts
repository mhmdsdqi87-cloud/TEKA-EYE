import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { requireOperator } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

const HOST_URL = process.env.TEKA_EYE_HOST_URL || "http://127.0.0.1:8787";
const HOST_TIMEOUT_MS = 5000;

type HostResult =
  | { ok: true; payload: Record<string, unknown> }
  | { ok: false; reason: string };

/**
 * Ask the real Python host (:8787) to run its kill switch. The response
 * is only "ok" when the host ACKNOWLEDGES the stop — a database-only
 * update is never reported as a full success.
 */
async function notifyHostEmergencyStop(): Promise<HostResult> {
  // The host no longer trusts bare loopback connections: local callers
  // must present the shared local IPC secret (TEKA_EYE_LOCAL_IPC_SECRET,
  // with the legacy TEKA_EYE_HOST_TOKEN name still accepted).
  const token =
    process.env.TEKA_EYE_LOCAL_IPC_SECRET || process.env.TEKA_EYE_HOST_TOKEN;
  try {
    const res = await fetch(`${HOST_URL}/api/security/emergency-stop`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({}),
      signal: AbortSignal.timeout(HOST_TIMEOUT_MS),
      cache: "no-store",
    });
    const payload = (await res.json().catch(() => null)) as Record<string, unknown> | null;
    if (!res.ok || !payload || typeof payload.stopped_sessions !== "number") {
      return { ok: false, reason: `HOST_HTTP_${res.status}` };
    }
    return { ok: true, payload };
  } catch {
    return { ok: false, reason: "HOST_UNREACHABLE" };
  }
}

/**
 * EMERGENCY DISCONNECT — the host owner's kill switch.
 *
 * Fires the kill switch on the REAL host (with acknowledgement), burns
 * unconsumed pairing codes, terminates every active Control Center
 * session and marks devices offline. The response reports host and
 * local results separately so the UI never shows a false "all clear".
 */
export async function POST(req: Request) {
  const gate = await requireOperator(req);
  if (!gate.ok) return gate.response;
  const rl = enforceRateLimit(req, "emergency", 6, 60_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  const host = await notifyHostEmergencyStop();

  const ended = await db.session.updateMany({
    where: { status: "ACTIVE" },
    data: { status: "ENDED", endedAt: new Date() },
  });
  const burned = await db.pairingCode.updateMany({
    where: { consumedAt: null },
    data: { consumedAt: new Date() },
  });
  const offline = await db.device.updateMany({
    where: { connectionStatus: "ONLINE" },
    data: { connectionStatus: "OFFLINE" },
  });

  await audit(
    "SECURITY",
    host.ok
      ? `EMERGENCY DISCONNECT acknowledged by host: ${JSON.stringify(host.payload)}; local: ${ended.count} session(s) ended, ${burned.count} pairing code(s) burned, ${offline.count} device(s) offline`
      : `EMERGENCY DISCONNECT — host NOT confirmed (${host.reason}); local-only teardown applied: ${ended.count} session(s) ended, ${burned.count} pairing code(s) burned, ${offline.count} device(s) offline`,
    "CRITICAL",
    null,
    { actor: "operator-console", result: host.ok ? "ok" : "error" }
  );

  return NextResponse.json(
    {
      ok: host.ok,
      host: host.ok ? host.payload : { error: host.reason },
      local: {
        endedSessions: ended.count,
        devicesOffline: offline.count,
        pairingCodesBurned: burned.count,
      },
    },
    { status: host.ok ? 200 : 502 }
  );
}
