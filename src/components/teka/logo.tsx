"use client";

import { useId } from "react";
import { cn } from "@/lib/utils";

/**
 * TEKA EYE logo — a futuristic aperture eye drawn in SVG so it stays crisp
 * at every size (app icon, dashboard, USB package, splash).
 */
export function TekaEyeLogo({
  size = 40,
  animated = false,
  className,
}: {
  size?: number;
  animated?: boolean;
  className?: string;
}) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const gradId = `tekaGold-${uid}`;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 96 96"
      fill="none"
      className={className}
      role="img"
      aria-label="TEKA EYE logo"
    >
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#E8C878" />
          <stop offset="1" stopColor="#C9A34A" />
        </linearGradient>
      </defs>
      <circle
        cx="48"
        cy="48"
        r="40"
        stroke="#C9A34A"
        strokeOpacity="0.55"
        strokeWidth="1.5"
        strokeDasharray="10 6"
        className={animated ? "teka-ring-rotate" : undefined}
      />
      <circle
        cx="48"
        cy="48"
        r="33"
        stroke="#C9A34A"
        strokeOpacity="0.22"
        strokeWidth="1"
      />
      <path
        d="M18 48 C30 32, 66 32, 78 48 C66 64, 30 64, 18 48 Z"
        stroke={`url(#${gradId})`}
        strokeWidth="2.2"
      />
      <g className={animated ? "teka-iris-in" : undefined}>
        <circle
          cx="48"
          cy="48"
          r="12"
          fill="#C9A34A"
          fillOpacity="0.12"
          stroke={`url(#${gradId})`}
          strokeWidth="2"
        />
        <circle cx="48" cy="48" r="5" fill={`url(#${gradId})`} />
        <circle cx="51.5" cy="44.5" r="1.5" fill="#F3F3F3" />
      </g>
      <g
        stroke="#C9A34A"
        strokeOpacity="0.6"
        strokeWidth="1.5"
        strokeLinecap="round"
      >
        <line x1="48" y1="4" x2="48" y2="9" />
        <line x1="48" y1="87" x2="48" y2="92" />
        <line x1="4" y1="48" x2="9" y2="48" />
        <line x1="87" y1="48" x2="92" y2="48" />
      </g>
    </svg>
  );
}

export function TekaWordmark({
  className,
  compact = false,
}: {
  className?: string;
  compact?: boolean;
}) {
  return (
    <div className={cn("select-none leading-none", className)}>
      <div className="text-gold-gradient font-semibold tracking-[0.32em] text-[15px]">
        TEKA EYE
      </div>
      {!compact && (
        <div className="mt-1 font-mono text-[9px] tracking-[0.3em] text-muted-foreground">
          THE EYE OF TEKA
        </div>
      )}
    </div>
  );
}
