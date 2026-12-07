import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { generatePairingCode } from "@/lib/server/tokens";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { requireOperator } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

const CODE_TTL_MS = 10 * 60 * 1000; // 10 minutes

export async function POST(req: Request) {
  const gate = await requireOperator(req);
  if (!gate.ok) return gate.response;
  const rl = enforceRateLimit(req, "pair-code", 10, 60_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  const code = generatePairingCode();
  const expiresAt = new Date(Date.now() + CODE_TTL_MS);
  await db.pairingCode.create({ data: { code, expiresAt } });
  await audit("DEVICE", `One-time pairing code generated (valid 10 minutes)`, "WARN", null, {
    actor: "operator-console",
    result: "ok",
  });

  return NextResponse.json({
    code,
    expiresAt: expiresAt.toISOString(),
    qrUrl: `/api/devices/pair/qr?code=${encodeURIComponent(code)}`,
  });
}
