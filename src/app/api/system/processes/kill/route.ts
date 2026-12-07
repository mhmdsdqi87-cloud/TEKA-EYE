import { NextResponse } from "next/server";
import { listProcesses, killProcess, ProcessError } from "@/lib/server/processes";
import { audit } from "@/lib/server/audit";
import { enforceRateLimit, rateLimitResponse } from "@/lib/server/rate-limit";
import { requireOperator } from "@/lib/server/auth";

export const dynamic = "force-dynamic";

export async function POST(req: Request) {
  const gate = await requireOperator(req);
  if (!gate.ok) return gate.response;
  const rl = enforceRateLimit(req, "kill", 10, 60_000);
  if (!rl.ok) return rateLimitResponse(rl.retryAfter);

  let body: { pid?: unknown };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "INVALID_BODY" }, { status: 400 });
  }
  const pid = Number(body.pid);
  if (!Number.isInteger(pid) || pid <= 0) {
    return NextResponse.json({ error: "INVALID_PID" }, { status: 400 });
  }

  const rows = await listProcesses();
  const row = rows.find((r) => r.pid === pid);
  if (!row) {
    return NextResponse.json(
      { error: "NOT_FOUND", message: `No process with PID ${pid}` },
      { status: 404 }
    );
  }

  try {
    await killProcess(pid);
  } catch (e) {
    if (e instanceof ProcessError) {
      if (e.code === "PROTECTED") {
        await audit("SECURITY", `Blocked termination of protected process ${row.name} (PID ${pid})`, "WARN", null, { actor: "operator-console", result: "denied" });
        return NextResponse.json({ error: "PROTECTED", message: e.message }, { status: 403 });
      }
      return NextResponse.json({ error: e.code, message: e.message }, { status: 404 });
    }
    throw e;
  }

  await audit("PROCESS", `Process terminated by host operator: ${row.name} (PID ${pid})`, "WARN", null, { actor: "operator-console", result: "ok" });
  return NextResponse.json({ ok: true, pid, name: row.name });
}
