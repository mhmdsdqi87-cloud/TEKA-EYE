import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";

export const dynamic = "force-dynamic";

const PROFILES = new Set(["VIEWER", "OPERATOR", "CONTROLLER", "ADMIN"]);

export async function PATCH(
  req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const rl = enforceRateLimit(req, "device-mutate", 30, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  const { id } = await params;
  let body: { action?: string; profile?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "INVALID_BODY" }, { status: 400 });
  }

  const device = await db.device.findUnique({ where: { id } });
  if (!device) {
    return NextResponse.json({ error: "NOT_FOUND", message: "Device not found" }, { status: 404 });
  }

  switch (body.action) {
    case "approve": {
      const profile =
        body.profile && PROFILES.has(body.profile) ? body.profile : "VIEWER";
      const updated = await db.device.update({
        where: { id },
        data: {
          status: "APPROVED",
          profile,
          connectionStatus: "ONLINE",
          lastSeenAt: new Date(),
        },
      });
      await audit(
        "DEVICE",
        `Device approved: "${device.name}" with profile ${profile}`,
        "INFO",
        id
      );
      return NextResponse.json({ ok: true, status: updated.status, profile: updated.profile });
    }
    case "reject": {
      await db.device.delete({ where: { id } });
      await audit("DEVICE", `Pairing request rejected: "${device.name}"`, "WARN", id);
      return NextResponse.json({ ok: true, deleted: true });
    }
    case "revoke": {
      await db.session.updateMany({
        where: { deviceId: id, status: "ACTIVE" },
        data: { status: "ENDED", endedAt: new Date() },
      });
      await db.device.update({
        where: { id },
        data: { status: "REVOKED", connectionStatus: "OFFLINE" },
      });
      await audit(
        "DEVICE",
        `Device revoked and sessions terminated: "${device.name}"`,
        "WARN",
        id
      );
      return NextResponse.json({ ok: true, status: "REVOKED" });
    }
    case "profile": {
      if (!body.profile || !PROFILES.has(body.profile)) {
        return NextResponse.json({ error: "INVALID_PROFILE" }, { status: 400 });
      }
      await db.device.update({ where: { id }, data: { profile: body.profile } });
      await audit(
        "DEVICE",
        `Permission profile changed to ${body.profile} for "${device.name}"`,
        "INFO",
        id
      );
      return NextResponse.json({ ok: true, profile: body.profile });
    }
    default:
      return NextResponse.json({ error: "UNKNOWN_ACTION" }, { status: 400 });
  }
}
