import { execFile } from "child_process";
import { promisify } from "util";

// Real process table via ps, with a protection policy for critical system
// processes and our own process tree. Termination always requires an explicit
// host-operator action and is audited upstream.

const exec = promisify(execFile);

export interface ProcessRow {
  pid: number;
  ppid: number;
  user: string;
  stat: string;
  cpu: number;
  mem: number;
  etime: string;
  name: string;
  args: string;
  killable: boolean;
}

export class ProcessError extends Error {
  code: "NOT_FOUND" | "PROTECTED";
  constructor(code: "NOT_FOUND" | "PROTECTED", message: string) {
    super(message);
    this.code = code;
  }
}

// Critical OS processes that must never be terminated from TEKA EYE.
const PROTECTED_NAMES = new Set([
  "systemd",
  "init",
  "kthreadd",
  "sshd",
  "caddy",
  "dbus-daemon",
  "smss.exe",
  "csrss.exe",
  "wininit.exe",
  "winlogon.exe",
  "services.exe",
  "lsass.exe",
  "svchost.exe",
  "dwm.exe",
  "explorer.exe",
  "Registry",
  "System",
  "Idle",
]);

export async function listProcesses(): Promise<ProcessRow[]> {
  const { stdout } = await exec("ps", [
    "-eo",
    "pid,ppid,user,stat,pcpu,pmem,etime,comm,args",
    "--no-headers",
  ]);
  const rows: Omit<ProcessRow, "killable">[] = [];
  for (const line of stdout.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    const cols = trimmed.split(/\s+/);
    if (cols.length < 8) continue;
    const row = {
      pid: Number(cols[0]),
      ppid: Number(cols[1]),
      user: cols[2],
      stat: cols[3],
      cpu: Number(cols[4]) || 0,
      mem: Number(cols[5]) || 0,
      etime: cols[6],
      name: cols[7],
      args: cols.slice(8).join(" ") || cols[7],
    };
    if (Number.isFinite(row.pid) && row.pid > 0) rows.push(row);
  }
  const ancestors = collectAncestors(rows);
  return rows
    .map((r) => ({
      ...r,
      killable: isKillable(r, ancestors),
    }))
    .sort((a, b) => b.cpu - a.cpu);
}

function collectAncestors(rows: { pid: number; ppid: number }[]): Set<number> {
  const byPid = new Map(rows.map((r) => [r.pid, r.ppid]));
  const ancestors = new Set<number>();
  let cursor: number | undefined = process.pid;
  for (let depth = 0; depth < 32 && cursor !== undefined; depth++) {
    ancestors.add(cursor);
    cursor = byPid.get(cursor);
  }
  return ancestors;
}

function isKillable(row: { pid: number; name: string }, ancestors: Set<number>): boolean {
  if (row.pid <= 1) return false;
  if (row.pid === process.pid) return false;
  if (ancestors.has(row.pid)) return false;
  return !PROTECTED_NAMES.has(row.name);
}

export async function killProcess(pid: number): Promise<void> {
  const rows = await listProcesses();
  const row = rows.find((r) => r.pid === pid);
  if (!row) throw new ProcessError("NOT_FOUND", `No process with PID ${pid}`);
  if (!row.killable) {
    throw new ProcessError(
      "PROTECTED",
      `"${row.name}" is a protected system process and cannot be terminated`
    );
  }
  try {
    process.kill(pid, "SIGTERM");
  } catch {
    throw new ProcessError("NOT_FOUND", `Process ${pid} already exited`);
  }
}

export async function getProcessDetail(pid: number): Promise<ProcessRow | null> {
  const rows = await listProcesses();
  return rows.find((r) => r.pid === pid) ?? null;
}
