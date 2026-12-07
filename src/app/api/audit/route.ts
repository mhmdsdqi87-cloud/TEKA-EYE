import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { ensureAuditSeed } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import type { AuditEntry } from "@/lib/teka/types";

export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const rl = enforceRateLimit(req, "audit", 60, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  await ensureAuditSeed();
  const url = new URL(req.url);
  const severity = url.searchParams.get("severity");
  const category = url.searchParams.get("category");
  const limit = Math.min(300, Math.max(1, Number(url.searchParams.get("limit") ?? 120)));

  const events = await db.auditEvent.findMany({
    where: {
      ...(severity && ["INFO", "WARN", "CRITICAL"].includes(severity)
        ? { severity }
        : {}),
      ...(category ? { category } : {}),
    },
    orderBy: { createdAt: "desc" },
    take: limit,
  });

  const entries: AuditEntry[] = events.map((e) => ({
    id: e.id,
    category: e.category,
    message: e.message,
    severity: e.severity as AuditEntry["severity"],
    deviceId: e.deviceId,
    createdAt: e.createdAt.toISOString(),
  }));

  return NextResponse.json({ events: entries });
}
