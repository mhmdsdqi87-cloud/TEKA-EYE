"use client";

import { cn } from "@/lib/utils";

export type Tone = "ok" | "warn" | "crit" | "dim" | "gold";

const TONE: Record<Tone, string> = {
  ok: "#5BBF83",
  warn: "#E8C878",
  crit: "#D9534F",
  dim: "#5c5c5c",
  gold: "#C9A34A",
};

export function StatusDot({
  tone = "ok",
  pulse = false,
  className,
}: {
  tone?: Tone;
  pulse?: boolean;
  className?: string;
}) {
  return (
    <span className={cn("relative inline-flex h-2 w-2", className)}>
      {pulse && (
        <span
          className="absolute inline-flex h-full w-full animate-ping rounded-full opacity-60"
          style={{ backgroundColor: TONE[tone] }}
        />
      )}
      <span
        className="relative inline-flex h-2 w-2 rounded-full"
        style={{ backgroundColor: TONE[tone] }}
      />
    </span>
  );
}

export function Pill({
  children,
  tone = "dim",
  className,
}: {
  children: React.ReactNode;
  tone?: Tone;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-medium uppercase tracking-[0.16em]",
        className
      )}
      style={{
        borderColor: `${TONE[tone]}44`,
        color: tone === "dim" ? "#929292" : TONE[tone],
        backgroundColor: `${TONE[tone]}0D`,
      }}
    >
      {children}
    </span>
  );
}

export function SeverityBadge({
  severity,
}: {
  severity: "INFO" | "WARN" | "CRITICAL";
}) {
  const tone: Tone = severity === "CRITICAL" ? "crit" : severity === "WARN" ? "warn" : "dim";
  return <Pill tone={tone}>{severity}</Pill>;
}
