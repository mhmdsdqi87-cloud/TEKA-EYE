import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { requireOperator } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

/** Operator action: end one active session. */
export async function POST(
  req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const gate = await requireOperator(req);
  if (!gate.ok) return gate.response;
  const rl = enforceRateLimit(req, "session-stop", 30, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  const { id } = await params;

  const session = await db.session.findUnique({
    where: { id },
    include: { device: true },
  });
  if (!session) {
    return NextResponse.json({ error: "NOT_FOUND", message: "Session not found" }, { status: 404 });
  }
  if (session.status !== "ACTIVE") {
    return NextResponse.json({ ok: true, status: "ENDED" });
  }

  await db.session.update({
    where: { id },
    data: { status: "ENDED", endedAt: new Date() },
  });
  await audit(
    "SESSION",
    `${session.kind} session ended for "${session.device.name}" by operator`,
    "INFO",
    session.deviceId,
    { actor: "operator-console", result: "ok" }
  );

  return NextResponse.json({ ok: true, status: "ENDED" });
}
