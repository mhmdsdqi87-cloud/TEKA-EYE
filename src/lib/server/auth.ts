import { NextResponse } from "next/server";
import crypto from "crypto";
import { db } from "@/lib/db";
import { audit } from "@/lib/server/audit";
import { hashToken, safeEqual } from "@/lib/server/tokens";

// Operator authentication for the TEKA EYE Control Center.
//
// The Control Center is an operator console: every privileged API route
// requires an authenticated operator session (or, for the session-start
// route, a verified device token). The operator identity is a PIN chosen
// at first-run setup and stored ONLY as scrypt(pin, salt). Console
// sessions are HttpOnly cookies backed by hashed tokens with an 8h TTL.
//
// The same module enforces the cross-site mutation guard: browsers attach
// an Origin header to every state-changing request, so a mismatching
// Origin on POST/PATCH/DELETE is refused (CSRF defense). API clients that
// send no Origin are unaffected.

export const CC_SESSION_COOKIE = "teka_cc_session";
const CC_SESSION_TTL_MS = 8 * 60 * 60 * 1000; // 8 hours
const MIN_PIN_LENGTH = 6;

export type Gate = { ok: true; operator: true } | { ok: false; response: NextResponse };

function readCookie(req: Request, name: string): string | null {
  const header = req.headers.get("cookie") || "";
  for (const part of header.split(";")) {
    const idx = part.indexOf("=");
    if (idx <= 0) continue;
    if (part.slice(0, idx).trim() !== name) continue;
    return decodeURIComponent(part.slice(idx + 1).trim());
  }
  return null;
}

function scryptHash(pin: string, salt: string): string {
  // N=16384 (default), r=8, p=1, 64-byte key — solid for a local console PIN.
  return crypto.scryptSync(pin.normalize("NFKC"), salt, 64).toString("hex");
}

/** True once an operator PIN has been configured. */
export async function isOperatorConfigured(): Promise<boolean> {
  const record = await db.operatorAuth.findFirst();
  return record !== null;
}

/** Create the operator PIN (first-run setup only; refuses when one exists). */
export async function setupOperatorPin(pin: string): Promise<boolean> {
  const trimmed = (pin ?? "").trim();
  if (trimmed.length < MIN_PIN_LENGTH) return false;
  const existing = await db.operatorAuth.findFirst();
  if (existing) return false;
  const salt = crypto.randomBytes(16).toString("hex");
  await db.operatorAuth.create({ data: { pinHash: scryptHash(trimmed, salt), salt } });
  await audit("SYSTEM", "Operator console credential created (first-run setup)", "INFO", null, {
    actor: "operator-console",
    result: "ok",
  });
  return true;
}

/** Verify a PIN and open an operator session; returns the raw cookie token. */
export async function loginOperator(pin: string): Promise<string | null> {
  const record = await db.operatorAuth.findFirst();
  if (!record) return null;
  const candidate = scryptHash((pin ?? "").normalize("NFKC"), record.salt);
  if (!safeEqual(candidate, record.pinHash)) {
    await audit("SECURITY", "Operator login refused — wrong PIN", "WARN", null, {
      actor: "unknown",
      result: "denied",
    });
    return null;
  }
  const token = crypto.randomBytes(32).toString("base64url");
  await db.operatorSession.create({
    data: {
      tokenHash: hashToken(token),
      expiresAt: new Date(Date.now() + CC_SESSION_TTL_MS),
    },
  });
  await db.operatorSession.deleteMany({ where: { expiresAt: { lt: new Date() } } });
  await audit("SESSION", "Operator console session opened", "INFO", null, {
    actor: "operator-console",
    result: "ok",
  });
  return token;
}

/** End the current operator session (logout). */
export async function logoutOperator(req: Request): Promise<void> {
  const token = readCookie(req, CC_SESSION_COOKIE);
  if (token) {
    await db.operatorSession.deleteMany({ where: { tokenHash: hashToken(token) } });
    await audit("SESSION", "Operator console session closed", "INFO", null, {
      actor: "operator-console",
      result: "ok",
    });
  }
}

/**
 * Cross-site mutation guard, usable standalone (credential endpoints
 * that cannot require an operator session) — browsers attach Origin to
 * every state-changing request, so a mismatching origin is refused.
 */
export function originGuard(req: Request): NextResponse | null {
  const method = req.method.toUpperCase();
  if (method === "GET" || method === "HEAD") return null;
  const origin = req.headers.get("origin");
  if (!origin) return null;
  const host = req.headers.get("host");
  let originHost = "";
  try {
    originHost = new URL(origin).host;
  } catch {
    originHost = "";
  }
  if (!host || originHost.toLowerCase() !== host.toLowerCase()) {
    return NextResponse.json({ error: "CSRF_BLOCKED" }, { status: 403 });
  }
  return null;
}

/**
 * Gate every privileged route: operator cookie required, plus a
 * cross-site Origin check on mutating methods.
 */
export async function requireOperator(req: Request): Promise<Gate> {
  // CSRF: browsers always attach Origin to state-changing requests.
  const csrf = originGuard(req);
  if (csrf) {
    await audit("SECURITY", "Cross-site request blocked by origin guard", "WARN", null, {
      result: "denied",
    });
    return { ok: false, response: csrf };
  }

  const configured = await db.operatorAuth.findFirst();
  if (!configured) {
    return {
      ok: false,
      response: NextResponse.json(
        { error: "OPERATOR_SETUP_REQUIRED", message: "Operator PIN is not configured yet" },
        { status: 503 }
      ),
    };
  }
  const token = readCookie(req, CC_SESSION_COOKIE);
  if (!token) {
    return {
      ok: false,
      response: NextResponse.json({ error: "UNAUTHENTICATED" }, { status: 401 }),
    };
  }
  const session = await db.operatorSession.findUnique({ where: { tokenHash: hashToken(token) } });
  if (!session || session.expiresAt.getTime() <= Date.now()) {
    if (session) {
      await db.operatorSession.delete({ where: { id: session.id } });
    }
    return {
      ok: false,
      response: NextResponse.json({ error: "UNAUTHENTICATED" }, { status: 401 }),
    };
  }
  return { ok: true, operator: true };
}

/**
 * Verify a device bearer token against the stored hash. Used by the
 * session-start route: a device must authenticate with its own token;
 * the operator console may open sessions via the operator cookie.
 */
export async function verifyDeviceToken(
  req: Request,
  device: { tokenHash: string | null; status: string }
): Promise<boolean> {
  const auth = req.headers.get("authorization");
  if (!auth?.startsWith("Bearer ")) return false;
  const presented = auth.slice(7).trim();
  if (!presented || !device.tokenHash || device.status !== "APPROVED") return false;
  return safeEqual(hashToken(presented), device.tokenHash);
}

/** Session kinds each profile may open (server-side policy). */
const PROFILE_KINDS: Record<string, Set<string>> = {
  VIEWER: new Set(["VIEW"]),
  OPERATOR: new Set(["VIEW", "FILES"]),
  CONTROLLER: new Set(["VIEW", "CONTROL", "FILES"]),
  ADMIN: new Set(["VIEW", "CONTROL", "FILES"]),
};

export function profileAllowsKind(profile: string, kind: string): boolean {
  return PROFILE_KINDS[profile]?.has(kind) ?? false;
}
