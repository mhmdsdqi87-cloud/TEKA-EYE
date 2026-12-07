import { promises as fs } from "fs";
import os from "os";
import { execFile } from "child_process";
import { promisify } from "util";

// Real hardware metrics read directly from the operating system.
// Every sensor is best-effort: unavailable metrics return null instead of throwing.

const exec = promisify(execFile);
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export interface DiskInfo {
  mount: string;
  fs: string;
  total: number;
  used: number;
  available: number;
  percent: number;
}

export interface NetInfo {
  iface: string;
  rxBytes: number;
  txBytes: number;
  rxRate: number; // bytes/sec
  txRate: number;
}

interface CpuSample {
  idle: number;
  total: number;
}

let lastCpu: { samples: CpuSample[]; ts: number } | null = null;
let lastNet: { ts: number; perIf: Map<string, { rx: number; tx: number }> } | null =
  null;

async function readCpuSamples(): Promise<CpuSample[]> {
  const raw = await fs.readFile("/proc/stat", "utf8");
  const lines = raw
    .split("\n")
    .filter((l) => l.startsWith("cpu"))
    .slice(0, 64);
  return lines.map((l) => {
    const parts = l
      .trim()
      .split(/\s+/)
      .slice(1)
      .map((v) => Number(v));
    const idle = (parts[3] ?? 0) + (parts[4] ?? 0); // idle + iowait
    const total = parts.reduce((a, b) => a + (Number.isFinite(b) ? b : 0), 0);
    return { idle, total };
  });
}

function cpuPct(prev: CpuSample[], cur: CpuSample[]): number[] {
  return prev.map((s, i) => {
    const c = cur[i];
    if (!c) return 0;
    const dTotal = c.total - s.total;
    const dIdle = c.idle - s.idle;
    if (dTotal <= 0) return 0;
    return Math.max(0, Math.min(100, ((dTotal - dIdle) / dTotal) * 100));
  });
}

async function cpuPercentages(): Promise<number[]> {
  const cur = await readCpuSamples();
  if (!lastCpu || Date.now() - lastCpu.ts < 250) {
    // First call or requests too close together: take a short paired sample.
    await sleep(300);
    const cur2 = await readCpuSamples();
    const pct = cpuPct(cur, cur2);
    lastCpu = { samples: cur2, ts: Date.now() };
    return pct;
  }
  const pct = cpuPct(lastCpu.samples, cur);
  lastCpu = { samples: cur, ts: Date.now() };
  return pct;
}

async function readMemory() {
  try {
    const raw = await fs.readFile("/proc/meminfo", "utf8");
    const field = (k: string) => {
      const m = raw.match(new RegExp(`^${k}:\\s+(\\d+)`, "m"));
      return m ? Number(m[1]) * 1024 : 0;
    };
    const total = field("MemTotal");
    const available = field("MemAvailable") || field("MemFree");
    const swapTotal = field("SwapTotal");
    const swapFree = field("SwapFree");
    const used = Math.max(0, total - available);
    return {
      total,
      used,
      available,
      percent: total ? Math.round((used / total) * 1000) / 10 : 0,
      swapTotal,
      swapUsed: Math.max(0, swapTotal - swapFree),
    };
  } catch {
    return null;
  }
}

async function readDisks(): Promise<DiskInfo[] | null> {
  try {
    const { stdout } = await exec("df", ["-P", "-k"]);
    const lines = stdout.trim().split("\n").slice(1);
    const seen = new Set<string>();
    const out: DiskInfo[] = [];
    for (const line of lines) {
      const cols = line.trim().split(/\s+/);
      if (cols.length < 6) continue;
      const [fsName, blocks, used, avail, cap, mount] = cols;
      const isReal = fsName.startsWith("/dev/") || fsName.startsWith("overlay");
      if (!isReal && mount !== "/") continue;
      if (seen.has(mount)) continue;
      seen.add(mount);
      out.push({
        mount,
        fs: fsName,
        total: Number(blocks) * 1024,
        used: Number(used) * 1024,
        available: Number(avail) * 1024,
        percent: Number(cap.replace("%", "")) || 0,
      });
    }
    return out.length ? out : null;
  } catch {
    return null;
  }
}

async function readNetwork(): Promise<NetInfo[] | null> {
  try {
    const raw = await fs.readFile("/proc/net/dev", "utf8");
    const ifaces: { iface: string; rx: number; tx: number }[] = [];
    for (const line of raw.split("\n").slice(2)) {
      const idx = line.indexOf(":");
      if (idx < 0) continue;
      const name = line.slice(0, idx).trim();
      const cols = line
        .slice(idx + 1)
        .trim()
        .split(/\s+/)
        .map(Number);
      if (Number.isFinite(cols[0]) && Number.isFinite(cols[8])) {
        ifaces.push({ iface: name, rx: cols[0], tx: cols[8] });
      }
    }
    if (!ifaces.length) return null;
    const now = Date.now();
    const perIf = new Map(ifaces.map((i) => [i.iface, { rx: i.rx, tx: i.tx }]));
    let result: NetInfo[];
    if (lastNet && now - lastNet.ts >= 250) {
      const dt = (now - lastNet.ts) / 1000;
      result = ifaces.map((i) => {
        const prev = lastNet?.perIf.get(i.iface);
        return {
          iface: i.iface,
          rxBytes: i.rx,
          txBytes: i.tx,
          rxRate: prev ? Math.max(0, (i.rx - prev.rx) / dt) : 0,
          txRate: prev ? Math.max(0, (i.tx - prev.tx) / dt) : 0,
        };
      });
    } else {
      result = ifaces.map((i) => ({
        iface: i.iface,
        rxBytes: i.rx,
        txBytes: i.tx,
        rxRate: 0,
        txRate: 0,
      }));
    }
    lastNet = { ts: now, perIf };
    return result;
  } catch {
    return null;
  }
}

async function readGpu(): Promise<string | null> {
  try {
    const { stdout } = await exec("lspci");
    const line = stdout
      .split("\n")
      .find((l) => /VGA|3D controller|Display controller/i.test(l));
    if (line) return line.replace(/^[0-9a-f:.]+\s+/, "").trim();
  } catch {
    /* lspci unavailable */
  }
  try {
    const { stdout } = await exec("nvidia-smi", [
      "--query-gpu=name",
      "--format=csv,noheader",
    ]);
    const first = stdout.trim().split("\n")[0];
    return first || null;
  } catch {
    return null;
  }
}

async function readBattery(): Promise<{ percent: number; state: string } | null> {
  try {
    const supplies = await fs.readdir("/sys/class/power_supply");
    const bat = supplies.find((s) => s.startsWith("BAT"));
    if (!bat) return null;
    const [capRaw, stateRaw] = await Promise.all([
      fs.readFile(`/sys/class/power_supply/${bat}/capacity`, "utf8"),
      fs.readFile(`/sys/class/power_supply/${bat}/status`, "utf8").catch(
        () => "unknown"
      ),
    ]);
    return {
      percent: Number(capRaw.trim()) || 0,
      state: stateRaw.trim().toUpperCase(),
    };
  } catch {
    return null;
  }
}

async function readUptime(): Promise<number> {
  try {
    const raw = await fs.readFile("/proc/uptime", "utf8");
    return Math.floor(Number(raw.split(" ")[0]));
  } catch {
    return Math.floor(os.uptime());
  }
}

async function readCpuModel(): Promise<string> {
  try {
    const raw = await fs.readFile("/proc/cpuinfo", "utf8");
    const m = raw.match(/^model name\s*:\s*(.+)$/m);
    if (m) return m[1].trim();
  } catch {
    /* fall through */
  }
  return os.cpus()[0]?.model ?? "Unknown processor";
}

async function readCpuFreq(): Promise<number | null> {
  try {
    const raw = await fs.readFile("/proc/cpuinfo", "utf8");
    const m = raw.match(/^cpu MHz\s*:\s*([\d.]+)/m);
    if (m) return Math.round(Number(m[1]));
  } catch {
    /* ignore */
  }
  return null;
}

export interface HostIdentity {
  hostname: string;
  platform: string;
  release: string;
  arch: string;
  cpuModel: string;
  cores: number;
  localIps: string[];
  version: string;
  agentStatus: "OFFLINE" | "ONLINE";
  vaultRoot: string;
}

export function hostIdentity(cpuModel?: string): HostIdentity {
  const platformNames: Record<string, string> = {
    linux: "Linux",
    win32: "Windows",
    darwin: "macOS",
  };
  const ips: string[] = [];
  for (const list of Object.values(os.networkInterfaces())) {
    for (const net of list ?? []) {
      if (!net.internal && net.family === "IPv4") ips.push(net.address);
    }
  }
  return {
    hostname: os.hostname(),
    platform: platformNames[os.platform()] ?? os.platform(),
    release: os.release(),
    arch: os.arch(),
    cpuModel: cpuModel || "Unknown processor",
    cores: os.cpus().length,
    localIps: ips,
    version: "1.0.0",
    // The desktop-capture/input agent only runs inside the Windows host build.
    agentStatus: "OFFLINE",
    vaultRoot: process.env.TEKA_VAULT_ROOT || "/home/z/my-project/teka-vault",
  };
}

export interface MetricsSnapshot {
  ts: number;
  host: HostIdentity;
  cpu: {
    percent: number;
    perCore: number[];
    cores: number;
    model: string;
    freqMhz: number | null;
  };
  memory: {
    total: number;
    used: number;
    available: number;
    percent: number;
    swapTotal: number;
    swapUsed: number;
  } | null;
  disks: DiskInfo[] | null;
  network: NetInfo[] | null;
  gpu: string | null;
  battery: { percent: number; state: string } | null;
  uptimeSec: number;
}

export async function getMetrics(): Promise<MetricsSnapshot> {
  const [cpuPcts, mem, disks, net, gpu, battery, uptimeSec, cpuModel, freq] =
    await Promise.all([
      cpuPercentages().catch(() => [0]),
      readMemory(),
      readDisks(),
      readNetwork(),
      readGpu().catch(() => null),
      readBattery().catch(() => null),
      readUptime().catch(() => 0),
      readCpuModel().catch(() => "Unknown processor"),
      readCpuFreq().catch(() => null),
    ]);
  const overall = cpuPcts[0] ?? 0;
  const perCore = cpuPcts.slice(1);
  return {
    ts: Date.now(),
    host: hostIdentity(cpuModel),
    cpu: {
      percent: Math.round(overall * 10) / 10,
      perCore: perCore.map((v) => Math.round(v * 10) / 10),
      cores: perCore.length || os.cpus().length,
      model: cpuModel,
      freqMhz: freq,
    },
    memory: mem,
    disks,
    network: net,
    gpu,
    battery,
    uptimeSec,
  };
}
