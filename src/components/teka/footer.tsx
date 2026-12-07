"use client";

import { useEffect, useState } from "react";
import { TekaEyeLogo } from "./logo";
import { StatusDot } from "./status";
import { CONSOLE_VERSION } from "@/lib/teka/version";

function TehranClock() {
  const [time, setTime] = useState<string | null>(null);
  useEffect(() => {
    const tick = () =>
      setTime(
        new Date().toLocaleTimeString("en-GB", {
          timeZone: "Asia/Tehran",
          hour12: false,
        })
      );
    tick();
    const t = setInterval(tick, 1000);
    return () => clearInterval(t);
  }, []);
  return (
    <span className="font-mono tabular-nums" suppressHydrationWarning>
      {time ?? "--:--:--"}
    </span>
  );
}

/**
 * Sticky footer: pinned to the bottom of the viewport on short pages and
 * pushed down naturally by content on long pages (mt-auto in the root flex column).
 */
export function Footer() {
  return (
    <footer className="mt-auto border-t border-border bg-[#0A0A0A] px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 md:px-6">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <div className="flex items-center gap-2.5">
          <TekaEyeLogo size={18} />
          <span className="tracking-wide">
            TEKA EYE <span className="text-gold-gradient font-semibold">v{CONSOLE_VERSION}</span>
            <span className="hidden sm:inline"> — The Eye of Teka</span>
          </span>
        </div>
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5 uppercase tracking-[0.16em]">
            <StatusDot tone="gold" pulse />
            Local network mode
          </span>
          <span className="hidden sm:inline" aria-label="Host local time">
            <TehranClock />
          </span>
        </div>
      </div>
    </footer>
  );
}
