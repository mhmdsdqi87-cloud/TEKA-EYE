import type { MetricsSnapshot } from "./types";

const UNITS = ["B", "KB", "MB", "GB", "TB", "PB"];

export function fmtBytes(n?: number | null): string {
  if (n === undefined || n === null || !Number.isFinite(n)) return "—";
  if (n < 1024) return `${Math.round(n)} B`;
  let v = n;
  let u = 0;
  while (v >= 1024 && u < UNITS.length - 1) {
    v /= 1024;
    u++;
  }
  return `${v >= 100 ? v.toFixed(0) : v.toFixed(1)} ${UNITS[u]}`;
}

export function fmtRate(bps?: number | null): string {
  if (bps === undefined || bps === null || !Number.isFinite(bps)) return "—";
  return `${fmtBytes(bps)}/s`;
}

export function fmtUptime(sec?: number | null): string {
  if (!sec || sec <= 0) return "—";
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.floor(sec % 60);
  const hh = String(h).padStart(2, "0");
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return d > 0 ? `${d}d ${hh}:${mm}:${ss}` : `${hh}:${mm}:${ss}`;
}

export function fmtDateTime(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("en-GB", {
    timeZone: "Asia/Tehran",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

export function pctTone(v: number): "ok" | "warn" | "crit" {
  if (v >= 85) return "crit";
  if (v >= 60) return "warn";
  return "ok";
}

export const TONE_COLOR: Record<"ok" | "warn" | "crit" | "dim", string> = {
  ok: "#5BBF83",
  warn: "#E8C878",
  crit: "#D9534F",
  dim: "#929292",
};

export function clamp(v: number, min = 0, max = 100): number {
  return Math.max(min, Math.min(max, v));
}

export function overallLoad(m: MetricsSnapshot | null): number {
  if (!m) return 0;
  const cpu = m.cpu?.percent ?? 0;
  const mem = m.memory?.percent ?? 0;
  return Math.round(((cpu + mem) / 2) * 10) / 10;
}
