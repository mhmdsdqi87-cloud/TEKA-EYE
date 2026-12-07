import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { audit } from "@/lib/server/audit";
import { hashToken, safeEqual } from "@/lib/server/tokens";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { profileAllowsKind, requireOperator, verifyDeviceToken } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

const KINDS = new Set(["VIEW", "CONTROL", "FILES"]);
const SESSION_TTL_MS = 60 * 60 * 1000; // sessions expire after one hour

/**
 * Start an authorized session for a paired device.
 *
 * Two authenticated callers exist:
 *  1. A real device client: must present "Authorization: Bearer <token>"
 *     matching its stored SHA-256 hash.
 *  2. The authenticated operator console (HttpOnly cookie).
 *
 * The session KIND is validated against the device's SERVER-SIDE profile:
 * a VIEWER device can never open a CONTROL or FILES session, no matter
 * what the request body claims. Every session carries a server-enforced
 * expiry and is audited with its true origin.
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
      deviceId,
      { actor: deviceId, result: "denied" }
    );
    return NextResponse.json(
      { error: "NOT_APPROVED", message: "Device is not approved for sessions" },
      { status: 403 }
    );
  }

  // Authentication: device token first, then the operator console gate.
  let source: "device token" | "operator console";
  if (await verifyDeviceToken(req, device)) {
    source = "device token";
  } else {
    const gate = await requireOperator(req);
    if (!gate.ok) return gate.response;
    source = "operator console";
  }

  // Authorization: the kind must be allowed by the server-side profile.
  if (!profileAllowsKind(device.profile, kind)) {
    await audit(
      "SECURITY",
      `Session kind ${kind} refused for "${device.name}" — profile ${device.profile} does not allow it`,
      "WARN",
      deviceId,
      { actor: device.id, result: "denied" }
    );
    return NextResponse.json(
      {
        error: "KIND_NOT_ALLOWED",
        message: `Profile ${device.profile} is not permitted to open a ${kind} session`,
      },
      { status: 403 }
    );
  }

  const session = await db.session.create({
    data: {
      deviceId,
      kind,
      expiresAt: new Date(Date.now() + SESSION_TTL_MS),
    },
    include: { device: true },
  });
  await db.device.update({
    where: { id: deviceId },
    data: { connectionStatus: "ONLINE", lastSeenAt: new Date() },
  });

  await audit(
    "SESSION",
    `${kind} session started for "${device.name}" via ${source} (profile ${device.profile}, expires in 1h)`,
    "INFO",
    deviceId,
    { actor: source === "device token" ? deviceId : "operator-console", result: "ok" }
  );

  return NextResponse.json({
    id: session.id,
    kind,
    status: "ACTIVE",
    startedAt: session.startedAt.toISOString(),
    expiresAt: (session.expiresAt ?? new Date(Date.now() + SESSION_TTL_MS)).toISOString(),
    deviceId,
    deviceName: device.name,
  });
}
