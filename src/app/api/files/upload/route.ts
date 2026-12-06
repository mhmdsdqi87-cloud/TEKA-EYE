import { promises as fsp } from "fs";
import path from "path";
import { resolveSafe, VaultError, VAULT_ROOT } from "@/lib/server/vault";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const MAX_UPLOAD_BYTES = 50 * 1024 * 1024; // 50 MB per transfer

export async function POST(req: Request) {
  const rl = enforceRateLimit(req, "files-up", 20, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  let form: FormData;
  try {
    form = await req.formData();
  } catch {
    return NextResponse.json({ error: "INVALID_FORM" }, { status: 400 });
  }

  const file = form.get("file");
  const dirRel = (form.get("path") ?? "").toString();

  if (!(file instanceof File)) {
    return NextResponse.json(
      { error: "NO_FILE", message: "No file provided" },
      { status: 400 }
    );
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return NextResponse.json(
      { error: "TOO_LARGE", message: "Transfer exceeds the 50 MB limit" },
      { status: 413 }
    );
  }

  let dirAbs: string;
  try {
    dirAbs = resolveSafe(dirRel);
  } catch (e) {
    if (e instanceof VaultError) {
      return NextResponse.json({ error: e.code, message: e.message }, { status: 403 });
    }
    throw e;
  }

  // Only keep the base name — never trust client-supplied paths.
  const safeName = path.basename(file.name).replace(/[\0/\\]/g, "_");
  if (!safeName || safeName === "." || safeName === "..") {
    return NextResponse.json({ error: "INVALID_NAME" }, { status: 400 });
  }

  const target = path.join(dirAbs, safeName);
  if (!target.startsWith(VAULT_ROOT + path.sep)) {
    return NextResponse.json({ error: "PATH_FORBIDDEN" }, { status: 403 });
  }

  const buf = Buffer.from(await file.arrayBuffer());
  await fsp.writeFile(target, buf);
  await audit("FILE", `Upload received: ${dirRel}/${safeName} (${buf.length} bytes)`);

  return NextResponse.json({ ok: true, name: safeName, size: buf.length, path: dirRel });
}
