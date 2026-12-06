"use client";

import {
  Cpu,
  MemoryStick,
  HardDrive,
  Network,
  BatteryCharging,
  Info,
} from "lucide-react";
import { Gauge, MeterBar } from "../charts";
import { usePolling } from "@/lib/teka/api";
import { fmtBytes, fmtRate, fmtUptime, pctTone } from "@/lib/teka/format";
import type { MetricsSnapshot } from "@/lib/teka/types";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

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

function Unavailable({ what }: { what: string }) {
  return (
    <div className="flex items-center gap-2 rounded-lg border border-dashed border-border px-3 py-2.5 text-xs text-muted-foreground">
      <Info className="h-3.5 w-3.5" />
      {what} — not available on this machine
    </div>
  );
}

export function MonitorView() {
  const { data: m, error, loading } = usePolling<MetricsSnapshot>(
    "/api/system/metrics",
    2000
  );

  if (loading && !m) {
    return (
      <div className="grid gap-4 md:grid-cols-2">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-56 rounded-xl bg-white/5" />
        ))}
      </div>
    );
  }
  if (error && !m) {
    return (
      <Card className="border-[#D9534F44]">
        <div className="text-sm text-[#D9534F]">Telemetry link lost — {error}</div>
      </Card>
    );
  }
  if (!m) return null;

  const mem = m.memory;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardTitle icon={Cpu}>Processor</CardTitle>
          <div className="flex flex-col items-center gap-4 sm:flex-row">
            <Gauge
              value={m.cpu.percent}
              label="CPU load"
              size={140}
              sub={m.cpu.freqMhz ? `${m.cpu.freqMhz} MHz` : undefined}
            />
            <div className="w-full space-y-2">
              <div className="truncate text-sm text-foreground" title={m.cpu.model}>
                {m.cpu.model}
              </div>
              <div className="text-xs text-muted-foreground">
                {m.cpu.cores} logical cores — {m.host.arch}
              </div>
              <div className="grid grid-cols-8 gap-1.5 sm:grid-cols-6">
                {m.cpu.perCore.map((c, i) => (
                  <div
                    key={i}
                    className="h-7 rounded-sm bg-white/[0.04] relative overflow-hidden"
                    title={`Core ${i}: ${c}%`}
                  >
                    <div
                      className="absolute bottom-0 w-full transition-all duration-500"
                      style={{
                        height: `${Math.max(4, c)}%`,
                        background:
                          pctTone(c) === "crit"
                            ? "#D9534F"
                            : pctTone(c) === "warn"
                              ? "#E8C878"
                              : "#C9A34A",
                        opacity: 0.8,
                      }}
                    />
                  </div>
                ))}
              </div>
            </div>
          </div>
        </Card>

        <Card>
          <CardTitle icon={MemoryStick}>Memory</CardTitle>
          {mem ? (
            <div className="space-y-4">
              <MeterBar
                label="Physical memory"
                value={mem.percent}
                sub={`${fmtBytes(mem.used)} / ${fmtBytes(mem.total)}`}
              />
              <MeterBar
                label="Available"
                value={(mem.available / Math.max(1, mem.total)) * 100}
                sub={fmtBytes(mem.available)}
                tone="ok"
              />
              {mem.swapTotal > 0 ? (
                <MeterBar
                  label="Swap"
                  value={(mem.swapUsed / mem.swapTotal) * 100}
                  sub={`${fmtBytes(mem.swapUsed)} / ${fmtBytes(mem.swapTotal)}`}
                />
              ) : (
                <Unavailable what="Swap" />
              )}
              <div className="flex justify-between border-t border-white/5 pt-3 text-xs text-muted-foreground">
                <span>
                  Used <span className="font-mono text-foreground">{fmtBytes(mem.used)}</span>
                </span>
                <span>
                  Free <span className="font-mono text-foreground">{fmtBytes(mem.available)}</span>
                </span>
              </div>
            </div>
          ) : (
            <Unavailable what="Memory metrics" />
          )}
        </Card>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardTitle icon={HardDrive}>Storage</CardTitle>
          {(m.disks?.length ?? 0) > 0 ? (
            <div className="space-y-4">
              {m.disks!.map((d) => (
                <MeterBar
                  key={d.mount}
                  label={`${d.mount} (${d.fs})`}
                  value={d.percent}
                  sub={`${fmtBytes(d.used)} / ${fmtBytes(d.total)} — free ${fmtBytes(d.available)}`}
                />
              ))}
            </div>
          ) : (
            <Unavailable what="Disk metrics" />
          )}
        </Card>

        <Card>
          <CardTitle icon={Network}>Network interfaces</CardTitle>
          {(m.network?.length ?? 0) > 0 ? (
            <div className="space-y-2">
              {m.network!.map((n) => (
                <div
                  key={n.iface}
                  className="flex items-center justify-between rounded-lg border border-border bg-white/[0.02] px-3 py-2"
                >
                  <span className="font-mono text-sm text-foreground">{n.iface}</span>
                  <span className="flex gap-4 font-mono text-xs">
                    <span className="text-[#5BBF83]">RX {fmtRate(n.rxRate)}</span>
                    <span className="text-[#E8C878]">TX {fmtRate(n.txRate)}</span>
                    <span className="hidden text-muted-foreground sm:inline">
                      total {fmtBytes(n.rxBytes)}/{fmtBytes(n.txBytes)}
                    </span>
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <Unavailable what="Network metrics" />
          )}
        </Card>
      </div>

      <Card>
        <CardTitle icon={Info}>System information</CardTitle>
        <div className="grid gap-x-8 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
          {[
            ["Operating system", `${m.host.platform} ${m.host.release}`],
            ["Kernel / build", m.host.release],
            ["Architecture", m.host.arch],
            ["Processor", m.cpu.model],
            ["Logical cores", String(m.cpu.cores)],
            ["Uptime", fmtUptime(m.uptimeSec)],
            ["GPU", m.gpu ?? "Not available"],
            [
              "Battery",
              m.battery ? `${m.battery.percent}% (${m.battery.state})` : "Not available",
            ],
            ["Local IP addresses", m.host.localIps.join(", ") || "None detected"],
            ["Control center version", m.host.version],
            ["Desktop capture agent", m.host.agentStatus === "ONLINE" ? "Online" : "Offline (Windows host build)"],
          ].map(([k, v]) => (
            <div key={k} className="flex items-baseline justify-between gap-3 border-b border-white/5 pb-2">
              <span className="text-xs text-muted-foreground">{k}</span>
              <span className="truncate text-right font-mono text-xs text-foreground" title={v}>
                {v}
              </span>
            </div>
          ))}
        </div>
        {m.battery === null && (
          <div className="mt-4 flex items-center gap-2">
            <BatteryCharging className="h-3.5 w-3.5 text-muted-foreground" />
            <span className="text-[11px] text-muted-foreground">
              Unavailable sensors are shown gracefully — the product never crashes on
              missing hardware telemetry.
            </span>
          </div>
        )}
      </Card>
    </div>
  );
}
