import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { audit } from "@/lib/server/audit";

export const dynamic = "force-dynamic";

export async function POST(
  _req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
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
    `${session.kind} session ended for "${session.device.name}"`,
    "INFO",
    session.deviceId
  );

  return NextResponse.json({ ok: true, status: "ENDED" });
}
