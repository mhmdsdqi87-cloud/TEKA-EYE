import { NextResponse } from "next/server";
import { getMetrics } from "@/lib/server/metrics";
import { ensureAuditSeed } from "@/lib/server/audit";
import { ensureVault } from "@/lib/server/vault";

export const dynamic = "force-dynamic";

export async function GET() {
  await ensureAuditSeed();
  await ensureVault();
  const metrics = await getMetrics();
  return NextResponse.json({ host: metrics.host, ts: Date.now() });
}
