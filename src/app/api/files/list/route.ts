import { NextResponse } from "next/server";
import { listDir, ensureVault, VaultError, VAULT_ROOT } from "@/lib/server/vault";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { requireOperator } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const gate = await requireOperator(req);
  if (!gate.ok) return gate.response;
  const rl = enforceRateLimit(req, "files-list", 60, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  await ensureVault();
  const url = new URL(req.url);
  const rel = url.searchParams.get("path") ?? "";

  try {
    const entries = await listDir(rel);
    return NextResponse.json({
      path: rel,
      root: VAULT_ROOT,
      entries,
    });
  } catch (e) {
    if (e instanceof VaultError) {
      const status = e.code === "NOT_FOUND" ? 404 : 403;
      return NextResponse.json({ error: e.code, message: e.message }, { status });
    }
    throw e;
  }
}
