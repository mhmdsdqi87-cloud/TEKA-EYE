import { NextResponse } from "next/server";
import { listProcesses } from "@/lib/server/processes";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { requireOperator } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const gate = await requireOperator(req);
  if (!gate.ok) return gate.response;
  const rl = enforceRateLimit(req, "processes", 40, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);
  try {
    const processes = await listProcesses();
    return NextResponse.json({ processes, count: processes.length });
  } catch {
    return NextResponse.json(
      { error: "PROCESSES_UNAVAILABLE", message: "Process table is temporarily unavailable" },
      { status: 503 }
    );
  }
}
