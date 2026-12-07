import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { CC_SESSION_COOKIE } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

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

/** Public operator-console status: drives the setup/login gate in the UI. */
export async function GET(req: Request) {
  const configured = (await db.operatorAuth.findFirst()) !== null;
  let authenticated = false;
  if (configured) {
    const token = readCookie(req, CC_SESSION_COOKIE);
    if (token) {
      const { hashToken } = await import("@/lib/server/tokens");
      const session = await db.operatorSession.findUnique({
        where: { tokenHash: hashToken(token) },
      });
      authenticated = session !== null && session.expiresAt.getTime() > Date.now();
    }
  }
  return NextResponse.json({ configured, authenticated });
}
