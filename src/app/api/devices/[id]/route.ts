import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { requireOperator } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

const PROFILES = new Set(["VIEWER", "OPERATOR", "CONTROLLER", "ADMIN"]);

/**
 * Operator-controlled device lifecycle. Every action requires an
 * authenticated operator console session, and the approval state machine
 * is enforced server-side:
 *
 * - approve: only PENDING devices can be approved (profile assignment);
 *   REVOKED devices can never be resurrected — they must re-pair.
 * - reject: only PENDING devices can be deleted.
 * - revoke: destroys the stored token hash (the credential cannot be
 *   resurrected by a status flip) and terminates live sessions.
 */
export async function PATCH(
  req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const gate = await requireOperator(req);
  if (!gate.ok) return gate.response;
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
      if (device.status === "REVOKED") {
        await audit(
          "SECURITY",
          `Approval refused for revoked device "${device.name}" — re-pairing required`,
          "WARN",
          id,
          { actor: "operator-console", result: "denied" }
        );
        return NextResponse.json(
          {
            error: "DEVICE_REVOKED",
            message: "Revoked devices cannot be approved again; a new pairing is required",
          },
          { status: 409 }
        );
      }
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
        id,
        { actor: "operator-console", result: "ok" }
      );
      return NextResponse.json({ ok: true, status: updated.status, profile: updated.profile });
    }
    case "reject": {
      if (device.status !== "PENDING") {
        return NextResponse.json(
          { error: "INVALID_STATE", message: "Only pending pairing requests can be rejected" },
          { status: 409 }
        );
      }
      await db.device.delete({ where: { id } });
      await audit("DEVICE", `Pairing request rejected: "${device.name}"`, "WARN", id, {
        actor: "operator-console",
        result: "ok",
      });
      return NextResponse.json({ ok: true, deleted: true });
    }
    case "revoke": {
      await db.session.updateMany({
        where: { deviceId: id, status: "ACTIVE" },
        data: { status: "ENDED", endedAt: new Date() },
      });
      await db.device.update({
        where: { id },
        data: {
          status: "REVOKED",
          connectionStatus: "OFFLINE",
          tokenHash: null,
          revokedAt: new Date(),
        },
      });
      await audit(
        "DEVICE",
        `Device revoked, token destroyed and sessions terminated: "${device.name}"`,
        "WARN",
        id,
        { actor: "operator-console", result: "ok" }
      );
      return NextResponse.json({ ok: true, status: "REVOKED" });
    }
    case "profile": {
      if (device.status === "REVOKED") {
        return NextResponse.json(
          { error: "DEVICE_REVOKED", message: "Revoked devices have no assignable profile" },
          { status: 409 }
        );
      }
      if (!body.profile || !PROFILES.has(body.profile)) {
        return NextResponse.json({ error: "INVALID_PROFILE" }, { status: 400 });
      }
      await db.device.update({ where: { id }, data: { profile: body.profile } });
      await audit(
        "DEVICE",
        `Permission profile changed to ${body.profile} for "${device.name}"`,
        "INFO",
        id,
        { actor: "operator-console", result: "ok" }
      );
      return NextResponse.json({ ok: true, profile: body.profile });
    }
    default:
      return NextResponse.json({ error: "UNKNOWN_ACTION" }, { status: 400 });
  }
}
