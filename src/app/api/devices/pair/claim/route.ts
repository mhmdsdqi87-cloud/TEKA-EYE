import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { generateSessionToken, hashToken } from "@/lib/server/tokens";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";

export const dynamic = "force-dynamic";

const DEVICE_TYPES = new Set(["WINDOWS", "ANDROID", "IPHONE", "TABLET"]);

/**
 * Claim a pairing code as a device.
 * On the Windows host this endpoint is called by the real mobile client.
 * In this control-center environment it is also used by the built-in
 * pairing simulator, which is clearly labeled in the UI.
 */
export async function POST(req: Request) {
  const rl = enforceRateLimit(req, "pair-claim", 6, 60_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  let body: { code?: string; name?: string; deviceType?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "INVALID_BODY" }, { status: 400 });
  }

  const code = (body.code ?? "").trim().toUpperCase();
  const name = (body.name ?? "").trim().slice(0, 60);
  const deviceType = (body.deviceType ?? "").toUpperCase();

  if (!code || !name || !DEVICE_TYPES.has(deviceType)) {
    return NextResponse.json(
      { error: "INVALID_REQUEST", message: "Code, device name and type are required" },
      { status: 400 }
    );
  }

  // Atomic single-use burn: the UPDATE only succeeds when the code is
  // still unconsumed and unexpired, so two concurrent claims of the same
  // code can never both pass (the previous find-then-update had a
  // check-then-act race).
  const claimed = await db.pairingCode.updateMany({
    where: {
      code,
      consumedAt: null,
      expiresAt: { gt: new Date() },
    },
    data: { consumedAt: new Date() },
  });

  if (claimed.count !== 1) {
    await audit(
      "SECURITY",
      `Authentication failure — invalid, expired or already-used pairing code attempted`,
      "WARN",
      null,
      { result: "denied" }
    );
    return NextResponse.json(
      { error: "INVALID_CODE", message: "This pairing code is invalid or expired" },
      { status: 403 }
    );
  }

  const token = generateSessionToken();
  const device = await db.device.create({
    data: {
      name,
      deviceType,
      status: "PENDING",
      profile: "VIEWER",
      tokenHash: hashToken(token),
    },
  });

  await audit(
    "DEVICE",
    `Pairing requested by "${name}" (${deviceType}) — awaiting host approval`,
    "INFO",
    device.id
  );

  // The token is returned exactly once and stored only as a hash.
  return NextResponse.json({
    deviceId: device.id,
    token,
    status: "PENDING",
  });
}
