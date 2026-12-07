import { NextResponse } from "next/server";
import { getMetrics } from "@/lib/server/metrics";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { requireOperator } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const gate = await requireOperator(req);
  if (!gate.ok) return gate.response;
  const rl = enforceRateLimit(req, "metrics", 60, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);
  try {
    const metrics = await getMetrics();
    return NextResponse.json(metrics);
  } catch {
    return NextResponse.json(
      { error: "METRICS_UNAVAILABLE", message: "System metrics are temporarily unavailable" },
      { status: 503 }
    );
  }
}
