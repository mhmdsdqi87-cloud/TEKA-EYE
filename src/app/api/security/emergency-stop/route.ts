import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";

export const dynamic = "force-dynamic";

/**
 * EMERGENCY DISCONNECT — the host owner's kill switch.
 * Terminates every active session and marks all devices offline, then logs
 * a CRITICAL audit event. Also surfaced as a persistent top-bar button.
 */
export async function POST(req: Request) {
  const rl = enforceRateLimit(req, "emergency", 6, 60_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  const ended = await db.session.updateMany({
    where: { status: "ACTIVE" },
    data: { status: "ENDED", endedAt: new Date() },
  });
  const offline = await db.device.updateMany({
    where: { connectionStatus: "ONLINE" },
    data: { connectionStatus: "OFFLINE" },
  });

  await audit(
    "SECURITY",
    `EMERGENCY DISCONNECT — all remote sessions terminated by host operator (${ended.count} session(s) ended, ${offline.count} device(s) set offline)`,
    "CRITICAL"
  );

  return NextResponse.json({
    ok: true,
    endedSessions: ended.count,
    devicesOffline: offline.count,
  });
}
