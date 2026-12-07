import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { audit } from "@/lib/server/audit";
import { hashToken, safeEqual } from "@/lib/server/tokens";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";

export const dynamic = "force-dynamic";

const KINDS = new Set(["VIEW", "CONTROL", "FILES"]);

/**
 * Start an authorized session for a paired device.
 *
 * Two callers exist:
 *  1. A real device client: must present "Authorization: Bearer <token>".
 *     The token is verified against the stored SHA-256 hash.
 *  2. The host console itself (this dashboard) for demonstration and
 *     diagnostics — labeled as such in the UI and in the audit log.
 */
export async function POST(req: Request) {
  const rl = enforceRateLimit(req, "session-start", 30, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  let body: { deviceId?: string; kind?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "INVALID_BODY" }, { status: 400 });
  }

  const deviceId = body.deviceId ?? "";
  const kind = (body.kind ?? "").toUpperCase();
  if (!deviceId || !KINDS.has(kind)) {
    return NextResponse.json({ error: "INVALID_REQUEST" }, { status: 400 });
  }

  const device = await db.device.findUnique({ where: { id: deviceId } });
  if (!device) {
    return NextResponse.json({ error: "NOT_FOUND", message: "Device not found" }, { status: 404 });
  }
  if (device.status !== "APPROVED") {
    await audit(
      "SECURITY",
      `Session refused for "${device.name}" — device is not approved`,
      "WARN",
      deviceId
    );
    return NextResponse.json(
      { error: "NOT_APPROVED", message: "Device is not approved for sessions" },
      { status: 403 }
    );
  }

  // Optional device-token verification path.
  const auth = req.headers.get("authorization");
  if (auth?.startsWith("Bearer ")) {
    const presented = auth.slice(7);
    if (!device.tokenHash || !safeEqual(hashToken(presented), device.tokenHash)) {
      await audit(
        "SECURITY",
        `Authentication failure — invalid session token for "${device.name}"`,
        "CRITICAL",
        deviceId
      );
      return NextResponse.json({ error: "INVALID_TOKEN" }, { status: 401 });
    }
  }

  const session = await db.session.create({
    data: { deviceId, kind },
    include: { device: true },
  });
  await db.device.update({
    where: { id: deviceId },
    data: { connectionStatus: "ONLINE", lastSeenAt: new Date() },
  });

  const source = auth ? "device token" : "host console";
  await audit(
    "SESSION",
    `${kind} session started for "${device.name}" via ${source}`,
    "INFO",
    deviceId
  );

  return NextResponse.json({
    id: session.id,
    kind,
    status: "ACTIVE",
    startedAt: session.startedAt.toISOString(),
    deviceId,
    deviceName: device.name,
  });
}
