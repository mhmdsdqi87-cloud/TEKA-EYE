import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { ensureAuditSeed } from "@/lib/server/audit";
import type { DeviceInfo, DevicesResponse, SessionInfo } from "@/lib/teka/types";

export const dynamic = "force-dynamic";

export async function GET() {
  await ensureAuditSeed();

  const [devices, sessions] = await Promise.all([
    db.device.findMany({
      orderBy: { createdAt: "desc" },
      include: {
        sessions: {
          where: { status: "ACTIVE" },
          select: { id: true },
        },
      },
    }),
    db.session.findMany({
      where: { status: "ACTIVE" },
      orderBy: { startedAt: "desc" },
      include: { device: true },
    }),
  ]);

  const deviceInfos: DeviceInfo[] = devices.map((d) => ({
    id: d.id,
    name: d.name,
    deviceType: d.deviceType as DeviceInfo["deviceType"],
    status: d.status as DeviceInfo["status"],
    profile: d.profile as DeviceInfo["profile"],
    connectionStatus: d.connectionStatus as DeviceInfo["connectionStatus"],
    createdAt: d.createdAt.toISOString(),
    lastSeenAt: d.lastSeenAt?.toISOString() ?? null,
    activeSessions: d.sessions.length,
  }));

  const sessionInfos: SessionInfo[] = sessions.map((s) => ({
    id: s.id,
    deviceId: s.deviceId,
    deviceName: s.device.name,
    deviceType: s.device.deviceType as SessionInfo["deviceType"],
    kind: s.kind as SessionInfo["kind"],
    status: s.status as SessionInfo["status"],
    startedAt: s.startedAt.toISOString(),
    endedAt: s.endedAt?.toISOString() ?? null,
  }));

  const response: DevicesResponse = {
    devices: deviceInfos,
    sessions: sessionInfos,
    pendingCount: deviceInfos.filter((d) => d.status === "PENDING").length,
  };
  return NextResponse.json(response);
}
