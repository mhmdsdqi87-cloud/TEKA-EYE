"use client";

import { useId } from "react";
import { TONE_COLOR, clamp, pctTone } from "@/lib/teka/format";

/** Circular gauge with animated gold arc — used for CPU / RAM. */
export function Gauge({
  value,
  label,
  sub,
  size = 132,
}: {
  value: number;
  label: string;
  sub?: string;
  size?: number;
}) {
  const v = clamp(value);
  const color = TONE_COLOR[pctTone(v)];
  const r = 52;
  const c = 2 * Math.PI * r;
  const filled = (v / 100) * c;
  return (
    <div className="flex flex-col items-center gap-2">
      <div className="relative" style={{ width: size, height: size }}>
        <svg
          viewBox="0 0 132 132"
          className="h-full w-full -rotate-90"
          aria-hidden
        >
          <circle cx="66" cy="66" r={r} fill="none" stroke="#1E1E1E" strokeWidth="8" />
          <circle
            cx="66"
            cy="66"
            r={r}
            fill="none"
            stroke={color}
            strokeWidth="8"
            strokeLinecap="round"
            strokeDasharray={`${filled} ${c}`}
            className="transition-all duration-700 ease-out"
          />
        </svg>
        <div className="absolute inset-0 flex items-center justify-center">
          <span
            className="font-mono text-[26px] font-semibold leading-none"
            style={{ color }}
          >
            {Math.round(v)}
            <span className="text-sm opacity-70">%</span>
          </span>
        </div>
      </div>
      <div className="text-center">
        <div className="text-[11px] font-medium uppercase tracking-[0.22em] text-muted-foreground">
          {label}
        </div>
        {sub && (
          <div className="mt-0.5 text-[11px] text-muted-foreground/70">{sub}</div>
        )}
      </div>
    </div>
  );
}

/** Gold area sparkline for live history. */
export function Sparkline({
  data,
  height = 56,
  color = "#C9A34A",
}: {
  data: number[];
  height?: number;
  color?: string;
}) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const gradId = `spark-${uid}`;
  const pts = data.length > 1 ? data : [0, 0];
  const max = Math.max(...pts, 10);
  const w = 100;
  const step = w / (pts.length - 1);
  const line = pts
    .map(
      (p, i) =>
        `${i === 0 ? "M" : "L"} ${(i * step).toFixed(2)} ${(
          height -
          (clamp(p, 0, Math.max(max, 1)) / max) * (height - 6) -
          2
        ).toFixed(2)}`
    )
    .join(" ");
  const area = `${line} L ${w} ${height} L 0 ${height} Z`;
  return (
    <svg
      viewBox={`0 0 ${w} ${height}`}
      preserveAspectRatio="none"
      className="h-full w-full"
      aria-hidden
    >
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={color} stopOpacity="0.28" />
          <stop offset="1" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill={`url(#${gradId})`} />
      <path
        d={line}
        fill="none"
        stroke={color}
        strokeWidth="1.5"
        vectorEffect="non-scaling-stroke"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Horizontal usage meter with label and value. */
export function MeterBar({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: number;
  sub?: string;
  tone?: "ok" | "warn" | "crit";
}) {
  const v = clamp(value);
  const color = TONE_COLOR[tone ?? pctTone(v)];
  return (
    <div>
      <div className="flex items-center justify-between text-xs">
        <span className="text-muted-foreground">{label}</span>
        <span className="font-mono" style={{ color }}>
          {sub ?? `${Math.round(v)}%`}
        </span>
      </div>
      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-white/5">
        <div
          className="h-full rounded-full transition-all duration-700 ease-out"
          style={{
            width: `${v}%`,
            background: `linear-gradient(90deg, ${color}88, ${color})`,
          }}
        />
      </div>
    </div>
  );
}
