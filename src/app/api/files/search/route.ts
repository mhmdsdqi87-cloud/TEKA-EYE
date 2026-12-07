import { NextResponse } from "next/server";
import { search, VaultError } from "@/lib/server/vault";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";

export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const rl = enforceRateLimit(req, "files-search", 20, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  const q = new URL(req.url).searchParams.get("q") ?? "";
  try {
    const results = await search(q);
    return NextResponse.json({ query: q, results });
  } catch (e) {
    if (e instanceof VaultError) {
      return NextResponse.json({ error: e.code, message: e.message }, { status: 403 });
    }
    throw e;
  }
}
