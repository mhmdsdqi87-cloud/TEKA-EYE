import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { ensureAuditSeed } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { requireOperator } from "@/lib/server/auth";
import type { AuditEntry } from "@/lib/teka/types";

export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const gate = await requireOperator(req);
  if (!gate.ok) return gate.response;
  const rl = enforceRateLimit(req, "audit", 60, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  await ensureAuditSeed();
  const url = new URL(req.url);
  const severity = url.searchParams.get("severity");
  const category = url.searchParams.get("category");
  const rawLimit = Number(url.searchParams.get("limit") ?? 120);
  const limit = Math.min(300, Number.isFinite(rawLimit) ? Math.max(1, Math.floor(rawLimit)) : 120);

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
    actor: e.actor,
    result: e.result,
    createdAt: e.createdAt.toISOString(),
  }));

  return NextResponse.json({ events: entries });
}
