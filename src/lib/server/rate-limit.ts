import { NextResponse } from "next/server";

// Fixed-window in-memory rate limiter for the Control Center API.
//
// Keying policy: a client fully controls X-Forwarded-For, so client-
// supplied headers are trusted ONLY when TEKA_CC_TRUST_PROXY=1 (i.e. the
// Control Center runs behind the hardened reverse proxy that sets
// X-Real-IP itself). Without that flag every untrusted caller shares a
// single per-route bucket, so header spoofing cannot buy fresh limits.
// On top of the per-client budget every route carries a global ceiling
// (10x the per-client limit) to blunt distributed floods.

interface Bucket {
  count: number;
  resetAt: number;
}

const buckets = new Map<string, Bucket>();

function clientKey(req: Request): string {
  if (process.env.TEKA_CC_TRUST_PROXY === "1") {
    const real = req.headers.get("x-real-ip")?.trim();
    if (real) return real;
    const fwd = req.headers.get("x-forwarded-for");
    if (fwd) return fwd.split(",")[0].trim();
    return "unknown";
  }
  return "direct"; // untrusted header zone: one shared bucket per route
}

function hit(key: string, limit: number, windowMs: number, now: number): number | null {
  const existing = buckets.get(key);
  if (!existing || existing.resetAt <= now) {
    buckets.set(key, { count: 1, resetAt: now + windowMs });
    return null;
  }
  existing.count += 1;
  if (existing.count > limit) {
    return Math.ceil((existing.resetAt - now) / 1000);
  }
  return null;
}

export function enforceRateLimit(
  req: Request,
  name: string,
  limit = 120,
  windowMs = 10_000
): { ok: boolean; retryAfter: number } {
  const now = Date.now();
  // Prune stale buckets occasionally to keep memory bounded.
  if (buckets.size > 5_000) {
    for (const [k, b] of buckets) if (b.resetAt <= now) buckets.delete(k);
  }
  const perClient = hit(`${name}:${clientKey(req)}`, limit, windowMs, now);
  const globalCeiling = hit(`global:${name}`, limit * 10, windowMs, now);
  const exceeded = perClient ?? globalCeiling;
  if (exceeded !== null) {
    return { ok: false, retryAfter: Math.max(1, exceeded) };
  }
  return { ok: true, retryAfter: 0 };
}

export function rateLimitResponse(retryAfter: number) {
  return NextResponse.json(
    { error: "RATE_LIMITED", message: "Too many requests. Slow down." },
    { status: 429, headers: { "Retry-After": String(Math.max(1, retryAfter)) } }
  );
}
