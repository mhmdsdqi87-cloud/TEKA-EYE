import { NextResponse } from "next/server";
import { logoutOperator, CC_SESSION_COOKIE } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

/** End the operator console session. */
export async function POST(req: Request) {
  await logoutOperator(req);
  const response = NextResponse.json({ ok: true });
  response.cookies.set({
    name: CC_SESSION_COOKIE,
    value: "",
    httpOnly: true,
    sameSite: "strict",
    path: "/",
    maxAge: 0,
  });
  return response;
}
