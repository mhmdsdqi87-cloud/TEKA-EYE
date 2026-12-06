"use client";

import { useState } from "react";
import {
  Cpu,
  MemoryStick,
  HardDrive,
  Network,
  BatteryCharging,
  MonitorPlay,
  MousePointer2,
  FolderOpen,
  ListTree,
  Smartphone,
  ShieldCheck,
  Server,
  ArrowUpRight,
} from "lucide-react";
import { Gauge, Sparkline, MeterBar } from "../charts";
import { Pill, StatusDot, SeverityBadge } from "../status";
import { TekaEyeLogo } from "../logo";
import { usePolling } from "@/lib/teka/api";
import { useTekaStore, type ViewKey } from "@/lib/teka/store";
import {
  fmtBytes,
  fmtRate,
  fmtUptime,
  fmtDateTime,
  pctTone,
} from "@/lib/teka/format";
import type {
  AuditEntry,
  DevicesResponse,
  MetricsSnapshot,
} from "@/lib/teka/types";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const MODULES: {
  key: ViewKey | null;
  title: string;
  desc: string;
  icon: React.ComponentType<{ className?: string }>;
  status: "ACTIVE" | "HOST AGENT";
}[] = [
  {
    key: null,
    title: "Desktop Viewer",
    desc: "Consent-based screen streaming with adjustable quality and fps.",
    icon: MonitorPlay,
    status: "HOST AGENT",
  },
  {
    key: null,
    title: "Input Control",
    desc: "Authorized mouse and keyboard with visible host-side indicators.",
    icon: MousePointer2,
    status: "HOST AGENT",
  },
  {
    key: "files",
    title: "File Manager",
    desc: "Sandboxed vault browsing and transfers to paired devices.",
    icon: FolderOpen,
    status: "ACTIVE",
  },
  {
    key: "processes",
    title: "Process Manager",
    desc: "Live process table with protected-process enforcement.",
    icon: ListTree,
    status: "ACTIVE",
  },
  {
    key: "devices",
    title: "Device Pairing",
    desc: "QR / one-time code pairing with host approval.",
    icon: Smartphone,
    status: "ACTIVE",
  },
  {
    key: "security",
    title: "Security Audit",
    desc: "Structured audit trail and emergency disconnect.",
    icon: ShieldCheck,
    status: "ACTIVE",
  },
];

function Card({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        "rounded-xl border border-border bg-card p-4 transition-colors hover:border-[#C9A34A33] md:p-5",
        className
      )}
    >
      {children}
    </div>
  );
}

function CardTitle({
  icon: Icon,
  children,
}: {
  icon: React.ComponentType<{ className?: string }>;
  children: React.ReactNode;
}) {
  return (
    <div className="mb-3 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
      <Icon className="h-3.5 w-3.5 text-[#C9A34A]" />
      {children}
    </div>
  );
}

export function DashboardView() {
  const { setView } = useTekaStore();
  const [cpuHist, setCpuHist] = useState<number[]>([]);
  const [memHist, setMemHist] = useState<number[]>([]);
  const [netHist, setNetHist] = useState<number[]>([]);
  const { data: m, error, loading } = usePolling<MetricsSnapshot>(
    "/api/system/metrics",
    2000,
    (snap) => {
      setCpuHist((h) => [...h.slice(-39), snap.cpu.percent]);
      setMemHist((h) => [...h.slice(-39), snap.memory?.percent ?? 0]);
      const total =
        snap.network?.reduce((a, i) => a + i.rxRate + i.txRate, 0) ?? 0;
      setNetHist((h) => [...h.slice(-39), total]);
    }
  );
  const { data: dev } = usePolling<DevicesResponse>("/api/devices", 4000);
  const { data: auditData } = usePolling<{ events: AuditEntry[] }>(
    "/api/audit?limit=8",
    5000
  );

  if (loading && !m) {
    return (
      <div className="grid gap-4 md:grid-cols-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <Skeleton key={i} className="h-40 rounded-xl bg-white/5" />
        ))}
      </div>
    );
  }

  if (error && !m) {
    return (
      <Card className="border-[#D9534F44]">
        <div className="flex items-center gap-3 text-sm text-[#D9534F]">
          <StatusDot tone="crit" />
          Telemetry link lost — {error}. Retrying automatically...
        </div>
      </Card>
    );
  }
  if (!m) return null;

  const approved = dev?.devices.filter((d) => d.status === "APPROVED") ?? [];
  const pending = dev?.devices.filter((d) => d.status === "PENDING") ?? [];
  const sessions = dev?.sessions ?? [];
  const memPct = m.memory?.percent ?? 0;
  const rx = m.network?.reduce((a, i) => a + i.rxRate, 0) ?? 0;
  const tx = m.network?.reduce((a, i) => a + i.txRate, 0) ?? 0;

  return (
    <div className="space-y-4">
      {/* Identity / sessions / network */}
      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardTitle icon={Server}>Host</CardTitle>
          <div className="flex items-start gap-3">
            <TekaEyeLogo size={44} />
            <div className="min-w-0">
              <div className="truncate font-mono text-lg font-semibold text-foreground">
                {m.host.hostname}
              </div>
              <div className="mt-1 text-xs text-muted-foreground">
                {m.host.platform} {m.host.release} — {m.host.arch}
              </div>
              <div className="mt-1 text-xs text-muted-foreground">
                {m.host.cores} cores — up {fmtUptime(m.uptimeSec)}
              </div>
              <div className="mt-2 flex flex-wrap gap-1">
                {m.host.localIps.slice(0, 3).map((ip) => (
                  <span
                    key={ip}
                    className="rounded border border-border bg-white/[0.03] px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground"
                  >
                    {ip}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </Card>

        <Card>
          <CardTitle icon={Smartphone}>Sessions & Devices</CardTitle>
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded-lg border border-border bg-white/[0.02] p-2.5">
              <div className="font-mono text-xl text-[#5BBF83]">
                {sessions.length}
              </div>
              <div className="mt-0.5 text-[10px] uppercase tracking-wider text-muted-foreground">
                Active
              </div>
            </div>
            <div className="rounded-lg border border-border bg-white/[0.02] p-2.5">
              <div className="font-mono text-xl text-[#C9A34A]">
                {approved.length}
              </div>
              <div className="mt-0.5 text-[10px] uppercase tracking-wider text-muted-foreground">
                Paired
              </div>
            </div>
            <div className="rounded-lg border border-border bg-white/[0.02] p-2.5">
              <div className="font-mono text-xl text-[#E8C878]">
                {pending.length}
              </div>
              <div className="mt-0.5 text-[10px] uppercase tracking-wider text-muted-foreground">
                Pending
              </div>
            </div>
          </div>
          <div className="mt-3 max-h-24 space-y-1.5 overflow-y-auto">
            {sessions.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No active remote sessions.
              </p>
            ) : (
              sessions.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between rounded-md border border-border bg-white/[0.02] px-2.5 py-1.5 text-xs"
                >
                  <span className="flex items-center gap-2">
                    <StatusDot tone="ok" pulse />
                    <span className="truncate text-foreground">{s.deviceName}</span>
                  </span>
                  <Pill tone="gold">{s.kind}</Pill>
                </div>
              ))
            )}
          </div>
        </Card>

        <Card>
          <CardTitle icon={Network}>Network I/O</CardTitle>
          <div className="h-16">
            <Sparkline data={netHist} color="#5BBF83" height={56} />
          </div>
          <div className="mt-2 flex justify-between font-mono text-xs">
            <span className="text-[#5BBF83]">RX {fmtRate(rx)}</span>
            <span className="text-[#E8C878]">TX {fmtRate(tx)}</span>
          </div>
          <div className="mt-3 space-y-1">
            {(m.network ?? []).slice(0, 3).map((n) => (
              <div
                key={n.iface}
                className="flex justify-between text-[11px] text-muted-foreground"
              >
                <span className="font-mono">{n.iface}</span>
                <span className="font-mono">
                  {fmtBytes(n.rxBytes)} / {fmtBytes(n.txBytes)}
                </span>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Gauges + storage */}
      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardTitle icon={Cpu}>Processor</CardTitle>
          <div className="flex flex-col items-center gap-3">
            <Gauge
              value={m.cpu.percent}
              label="CPU load"
              sub={`${m.cpu.cores} cores${m.cpu.freqMhz ? ` — ${m.cpu.freqMhz} MHz` : ""}`}
            />
            <div className="h-12 w-full">
              <Sparkline data={cpuHist} height={44} />
            </div>
            <div className="grid w-full grid-cols-8 gap-1">
              {m.cpu.perCore.slice(0, 16).map((c, i) => (
                <div
                  key={i}
                  className="h-6 rounded-sm bg-white/[0.04] relative overflow-hidden"
                  title={`Core ${i}: ${c}%`}
                >
                  <div
                    className="absolute bottom-0 w-full transition-all duration-500"
                    style={{
                      height: `${Math.max(4, c)}%`,
                      background: pctTone(c) === "crit" ? "#D9534F" : pctTone(c) === "warn" ? "#E8C878" : "#C9A34A",
                      opacity: 0.75,
                    }}
                  />
                </div>
              ))}
            </div>
          </div>
        </Card>

        <Card>
          <CardTitle icon={MemoryStick}>Memory</CardTitle>
          <div className="flex flex-col items-center gap-3">
            <Gauge
              value={memPct}
              label="RAM usage"
              sub={
                m.memory
                  ? `${fmtBytes(m.memory.used)} of ${fmtBytes(m.memory.total)}`
                  : "Unavailable"
              }
            />
            <div className="h-12 w-full">
              <Sparkline data={memHist} height={44} color="#E8C878" />
            </div>
            {m.memory && m.memory.swapTotal > 0 && (
              <div className="w-full">
                <MeterBar
                  label="Swap"
                  value={(m.memory.swapUsed / m.memory.swapTotal) * 100}
                  sub={`${fmtBytes(m.memory.swapUsed)} / ${fmtBytes(m.memory.swapTotal)}`}
                />
              </div>
            )}
          </div>
        </Card>

        <Card>
          <CardTitle icon={HardDrive}>Storage</CardTitle>
          <div className="space-y-4">
            {(m.disks ?? []).slice(0, 4).map((d) => (
              <MeterBar
                key={d.mount}
                label={d.mount}
                value={d.percent}
                sub={`${fmtBytes(d.used)} / ${fmtBytes(d.total)}`}
              />
            ))}
            {!m.disks && (
              <p className="text-xs text-muted-foreground">
                Storage metrics unavailable on this platform.
              </p>
            )}
            <div className="grid grid-cols-2 gap-3 border-t border-white/5 pt-3">
              <div>
                <div className="text-[10px] uppercase tracking-wider text-muted-foreground">
                  GPU
                </div>
                <div className="mt-1 truncate text-xs text-foreground" title={m.gpu ?? ""}>
                  {m.gpu ?? (
                    <span className="font-mono text-muted-foreground">
                      NOT AVAILABLE
                    </span>
                  )}
                </div>
              </div>
              <div>
                <div className="text-[10px] uppercase tracking-wider text-muted-foreground">
                  Battery
                </div>
                <div className="mt-1 flex items-center gap-1 text-xs">
                  {m.battery ? (
                    <>
                      <BatteryCharging className="h-3.5 w-3.5 text-[#5BBF83]" />
                      <span className="font-mono text-foreground">
                        {m.battery.percent}% {m.battery.state}
                      </span>
                    </>
                  ) : (
                    <span className="font-mono text-muted-foreground">
                      NOT AVAILABLE
                    </span>
                  )}
                </div>
              </div>
            </div>
          </div>
        </Card>
      </div>

      {/* Activity + modules */}
      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-2">
          <CardTitle icon={ShieldCheck}>Recent Activity</CardTitle>
          <div className="max-h-96 space-y-2 overflow-y-auto pr-1">
            {(auditData?.events ?? []).map((e) => (
              <div
                key={e.id}
                className="flex items-start gap-2.5 rounded-lg border border-border bg-white/[0.02] px-3 py-2"
              >
                <div className="mt-1">
                  <StatusDot
                    tone={
                      e.severity === "CRITICAL"
                        ? "crit"
                        : e.severity === "WARN"
                          ? "warn"
                          : "dim"
                    }
                  />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[10px] tracking-wider text-muted-foreground">
                      {e.category}
                    </span>
                    <span className="font-mono text-[10px] text-muted-foreground/70">
                      {fmtDateTime(e.createdAt)}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs leading-snug text-foreground/90">
                    {e.message}
                  </p>
                </div>
              </div>
            ))}
            {auditData && auditData.events.length === 0 && (
              <p className="text-xs text-muted-foreground">No activity yet.</p>
            )}
          </div>
        </Card>

        <div className="grid gap-4 sm:grid-cols-2 lg:col-span-3">
          {MODULES.map(({ key, title, desc, icon: Icon, status }) => (
            <button
              key={title}
              onClick={() => key && setView(key)}
              disabled={!key}
              className={cn(
                "group rounded-xl border border-border bg-card p-4 text-left transition-all hover:border-[#C9A34A55] md:p-5",
                key && "cursor-pointer hover:bg-white/[0.02]",
                !key && "cursor-default opacity-80"
              )}
            >
              <div className="flex items-start justify-between">
                <Icon className="h-5 w-5 text-[#C9A34A]" />
                <Pill tone={status === "ACTIVE" ? "ok" : "dim"}>{status}</Pill>
              </div>
              <div className="mt-3 flex items-center gap-1.5 text-sm font-semibold tracking-wide">
                {title}
                {key && (
                  <ArrowUpRight className="h-3.5 w-3.5 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[#C9A34A]" />
                )}
              </div>
              <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                {desc}
              </p>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
