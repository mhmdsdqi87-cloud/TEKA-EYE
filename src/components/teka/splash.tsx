"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { TekaEyeLogo, TekaWordmark } from "./logo";

const BOOT_LINES = [
  "INITIALIZING SECURE LOCAL CORE",
  "MOUNTING DEVICE REGISTRY",
  "CALIBRATING LIVE TELEMETRY",
  "LOCAL NETWORK MODE — READY",
];

/**
 * Professional loading screen: the aperture eye draws itself, the wordmark
 * fades in, and boot status lines cycle. Auto-dismisses via parent.
 */
export function Splash() {
  const [line, setLine] = useState(0);

  useEffect(() => {
    const t = setInterval(() => {
      setLine((l) => Math.min(l + 1, BOOT_LINES.length - 1));
    }, 450);
    return () => clearInterval(t);
  }, []);

  return (
    <motion.div
      className="fixed inset-0 z-[100] flex flex-col items-center justify-center bg-[#080808]"
      exit={{ opacity: 0, transition: { duration: 0.55, ease: "easeOut" } }}
      role="status"
      aria-label="TEKA EYE is starting"
    >
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.35]"
        style={{
          background:
            "radial-gradient(ellipse 60% 45% at 50% 42%, rgba(201,163,74,0.10), transparent 70%)",
        }}
      />
      <div className="relative flex flex-col items-center">
        <TekaEyeLogo size={128} animated />
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.35, duration: 0.7 }}
          className="mt-7"
        >
          <TekaWordmark className="scale-125" />
        </motion.div>
        <div className="mt-10 h-px w-56 overflow-hidden rounded-full bg-white/10">
          <div className="teka-load-bar h-full bg-gradient-to-r from-[#8F7430] via-[#C9A34A] to-[#E8C878]" />
        </div>
        <div className="mt-4 h-4 font-mono text-[10px] tracking-[0.28em] text-muted-foreground">
          {BOOT_LINES[line]}
        </div>
      </div>
    </motion.div>
  );
}
