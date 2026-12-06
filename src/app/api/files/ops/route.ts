import { NextResponse } from "next/server";
import {
  mkdir,
  rename,
  remove,
  copy,
  move,
  VaultError,
} from "@/lib/server/vault";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";

export const dynamic = "force-dynamic";

type FileOpBody = {
  action?: string;
  path?: string;
  destination?: string;
  name?: string;
  recursive?: boolean;
};

export async function POST(req: Request) {
  const rl = enforceRateLimit(req, "files-ops", 30, 10_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  let body: FileOpBody;
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "INVALID_BODY" }, { status: 400 });
  }

  const pathRel = (body.path ?? "").toString();
  const destination = (body.destination ?? "").toString();
  const name = (body.name ?? "").toString();

  try {
    switch (body.action) {
      case "mkdir": {
        await mkdir(pathRel);
        await audit("FILE", `Folder created: /${pathRel}`);
        return NextResponse.json({ ok: true, action: "mkdir" });
      }
      case "rename": {
        await rename(pathRel, name);
        await audit("FILE", `Renamed /${pathRel} to "${name}"`);
        return NextResponse.json({ ok: true, action: "rename" });
      }
      case "delete": {
        await remove(pathRel, body.recursive === true);
        await audit("FILE", `Deleted /${pathRel}`, "WARN");
        return NextResponse.json({ ok: true, action: "delete" });
      }
      case "copy": {
        await copy(pathRel, destination);
        await audit("FILE", `Copied /${pathRel} to /${destination}`);
        return NextResponse.json({ ok: true, action: "copy" });
      }
      case "move": {
        await move(pathRel, destination);
        await audit("FILE", `Moved /${pathRel} to /${destination}`);
        return NextResponse.json({ ok: true, action: "move" });
      }
      default:
        return NextResponse.json({ error: "UNKNOWN_ACTION" }, { status: 400 });
    }
  } catch (e) {
    if (e instanceof VaultError) {
      const status =
        e.code === "NOT_FOUND"
          ? 404
          : e.code === "CONFLICT"
            ? 409
            : e.code === "INVALID_TARGET"
              ? 400
              : 403;
      return NextResponse.json({ error: e.code, message: e.message }, { status });
    }
    throw e;
  }
}
