import { NextResponse } from "next/server";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { isOperatorConfigured, loginOperator, originGuard, setupOperatorPin, CC_SESSION_COOKIE } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

const SESSION_MAX_AGE_S = 8 * 60 * 60;

/**
 * Operator credential endpoint: creates the PIN on first run, otherwise
 * verifies it and opens a console session. Rate limited hard because it
 * is the one credential check on the Control Center.
 */
export async function POST(req: Request) {
  const csrf = originGuard(req);
  if (csrf) return csrf;
  const rl = enforceRateLimit(req, "operator-auth", 10, 60_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  let body: { pin?: string };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "INVALID_BODY" }, { status: 400 });
  }
  const pin = (body.pin ?? "").trim();

  const configured = await isOperatorConfigured();
  if (!configured) {
    const created = await setupOperatorPin(pin);
    if (!created) {
      return NextResponse.json(
        {
          error: "WEAK_PIN",
          message: "PIN must be at least 6 characters",
        },
        { status: 400 }
      );
    }
    const token = await loginOperator(pin);
    const response = NextResponse.json({ ok: true, configured: true, authenticated: true });
    response.cookies.set({
      name: CC_SESSION_COOKIE,
      value: token ?? "",
      httpOnly: true,
      sameSite: "strict",
      path: "/",
      maxAge: SESSION_MAX_AGE_S,
    });
    return response;
  }

  const token = await loginOperator(pin);
  if (!token) {
    return NextResponse.json(
      { error: "INVALID_PIN", message: "Wrong operator PIN" },
      { status: 401 }
    );
  }
  const response = NextResponse.json({ ok: true, configured: true, authenticated: true });
  response.cookies.set({
    name: CC_SESSION_COOKIE,
    value: token,
    httpOnly: true,
    sameSite: "strict",
    path: "/",
    maxAge: SESSION_MAX_AGE_S,
  });
  return response;
}
