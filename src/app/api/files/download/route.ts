import { NextResponse } from "next/server";
import { createReadStream } from "fs";
import path from "path";
import { Readable } from "stream";
import { statSafe, VaultError } from "@/lib/server/vault";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { requireOperator } from "@/lib/server/auth";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const MIME: Record<string, string> = {
  txt: "text/plain",
  md: "text/plain",
  json: "application/json",
  csv: "text/csv",
  log: "text/plain",
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  gif: "image/gif",
  svg: "image/svg+xml",
  webp: "image/webp",
  pdf: "application/pdf",
  zip: "application/zip",
  mp3: "audio/mpeg",
  mp4: "video/mp4",
};

/** RFC 6266-safe Content-Disposition value (quotes/control chars escaped). */
function contentDisposition(name: string): string {
  const sanitized = name.replace(/[^A-Za-z0-9._ ()-]/g, "_");
  return `attachment; filename="${sanitized}"; filename*=UTF-8''${encodeURIComponent(name)}`;
}

function vaultErrorResponse(e: unknown): NextResponse {
  if (e instanceof VaultError) {
    const status =
      e.code === "NOT_FOUND" ? 404 : e.code === "INVALID_TARGET" ? 400 : 403;
    return NextResponse.json({ error: e.code, message: e.message }, { status });
  }
  throw e;
}

export async function GET(req: Request) {
  const gate = await requireOperator(req);
  if (!gate.ok) return gate.response;
  const rl = enforceRateLimit(req, "files-dl", 30, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  const url = new URL(req.url);
  const rel = url.searchParams.get("path") ?? "";

  let target: { real: string; isFile: boolean; size: number };
  try {
    const resolved = await statSafe(rel);
    if (!resolved) {
      return NextResponse.json({ error: "NOT_FOUND", message: "File not found" }, { status: 404 });
    }
    target = resolved;
    if (!target.isFile) {
      return NextResponse.json(
        { error: "INVALID_TARGET", message: "Path is not a file" },
        { status: 400 }
      );
    }
  } catch (e) {
    return vaultErrorResponse(e);
  }

  const name = path.basename(target.real);
  const ext = path.extname(name).replace(".", "").toLowerCase();
  await audit("FILE", `Download started: /${rel} (${target.size} bytes)`, "INFO", null, {
    actor: "operator-console",
    result: "ok",
  });

  const stream = createReadStream(target.real);
  const webStream = Readable.toWeb(stream) as unknown as ReadableStream;
  return new Response(webStream, {
    headers: {
      "Content-Type": MIME[ext] ?? "application/octet-stream",
      "Content-Disposition": contentDisposition(name),
      "Content-Length": String(target.size),
      "Cache-Control": "no-store",
    },
  });
}
