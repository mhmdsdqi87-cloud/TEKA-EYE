import { createReadStream, promises as fsp } from "fs";
import path from "path";
import { Readable } from "stream";
import { resolveSafe, VaultError } from "@/lib/server/vault";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";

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

export async function GET(req: Request) {
  const rl = enforceRateLimit(req, "files-dl", 30, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  const url = new URL(req.url);
  const rel = url.searchParams.get("path") ?? "";

  let abs: string;
  try {
    abs = resolveSafe(rel);
  } catch (e) {
    if (e instanceof VaultError) {
      return NextResponse.json({ error: e.code, message: e.message }, { status: 403 });
    }
    throw e;
  }

  const st = await fsp.stat(abs).catch(() => null);
  if (!st || !st.isFile()) {
    return NextResponse.json(
      { error: "NOT_FOUND", message: "File not found" },
      { status: 404 }
    );
  }

  const name = path.basename(abs);
  const ext = path.extname(name).replace(".", "").toLowerCase();
  await audit("FILE", `Download started: /${rel} (${st.size} bytes)`);

  const stream = createReadStream(abs);
  const webStream = Readable.toWeb(stream) as unknown as ReadableStream;
  return new Response(webStream, {
    headers: {
      "Content-Type": MIME[ext] ?? "application/octet-stream",
      "Content-Disposition": `attachment; filename="${name}"`,
      "Content-Length": String(st.size),
      "Cache-Control": "no-store",
    },
  });
}
