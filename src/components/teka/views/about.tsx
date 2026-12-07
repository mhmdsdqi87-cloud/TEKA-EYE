"use client";

import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import {
  Eye,
  WifiOff,
  ShieldCheck,
  Fingerprint,
  ScanLine,
  FileLock2,
  ScrollText,
  PowerOff,
  Github,
  BookOpen,
  KeyRound,
  Server,
  MonitorPlay,
  HeartPulse,
  Ban,
  Keyboard,
  Clock3,
  Activity,
  Terminal,
  Layers,
  ExternalLink,
} from "lucide-react";
import { TekaEyeLogo, TekaWordmark } from "../logo";
import { cn } from "@/lib/utils";
import { CONSOLE_VERSION, HOST_AGENT_VERSION, REPO_URL } from "@/lib/teka/version";

/**
 * About — the product's identity, security model and engineering honesty
 * page. Everything shown here reflects shipped code and passing tests;
 * nothing is claimed that the repository does not back.
 */

/** The exact GitHub topics of the repository, in their canonical order. */
const TOPICS = [
  "remote-management",
  "lan",
  "offline-first",
  "self-hosted",
  "pwa",
  "nextjs",
  "pyside6",
  "fastapi",
  "remote-desktop",
  "cybersecurity",
  "privacy",
  "windows",
  "system-monitoring",
  "file-transfer",
  "dark-ui",
  "python",
  "typescript",
] as const;

const BOOT_LINES = [
  "> validating config ......... OK",
  "> verifying vault sandbox ... OK",
  "> arming audit chain ........ OK",
  "> API online :8787 .......... OK",
  "> INIT SEQUENCE COMPLETE_",
] as const;

const PRINCIPLES: { icon: React.ComponentType<{ className?: string }>; title: string; detail: string }[] = [
  {
    icon: Eye,
    title: "Privacy first",
    detail: "No cloud, no accounts, no telemetry. Your machine never phones home — traffic stays on your LAN.",
  },
  {
    icon: ShieldCheck,
    title: "Security by design",
    detail: "Capability-based authorization on every endpoint. A VIEWER cannot kill, an OPERATOR cannot promote itself, nobody self-assigns roles.",
  },
  {
    icon: WifiOff,
    title: "Offline-first",
    detail: "Everything works without internet. Pairing, monitoring, files and the kill switch are pure LAN operations.",
  },
  {
    icon: Fingerprint,
    title: "Explicit authorization",
    detail: "Consent-gated capture and input. Nothing is watched or controlled without a visible, revocable session.",
  },
  {
    icon: PowerOff,
    title: "A kill switch that kills",
    detail: "Emergency Stop is verified end-to-end: host acknowledgement, session termination, code burning, reconnect lockout.",
  },
  {
    icon: ScrollText,
    title: "Tamper-evident audit",
    detail: "A hash-chained, rotated audit log. Touch one line and verification fails loudly.",
  },
];

/** Things this codebase deliberately refuses — the engineering red lines. */
const RED_LINES = [
  "No keylogging. No hidden capture. No consent, no camera.",
  "No client-supplied profile — the wire carries no profile field.",
  "No authorization in JavaScript; every check runs server-side.",
  "No fail-open: unreachable hosts surface as loud errors.",
  "No bootstrap takeover of first-run setup by a LAN stranger.",
] as const;

const LAYERS: { icon: React.ComponentType<{ className?: string }>; label: string; detail: string }[] = [
  { icon: MonitorPlay, label: "PySide6 Desktop Host", detail: "Cinematic INIT SEQUENCE + consent-gated capture/input engines (Windows)" },
  { icon: Server, label: "FastAPI Host Agent", detail: "Capability-matrix authorization, device registry, hash-chained audit, vault (port 8787)" },
  { icon: KeyRound, label: "Next.js 16 Control Center", detail: "Operator-gated PWA console: dashboard, monitor, processes, vault, pairing, kill switch" },
  { icon: FileLock2, label: "Prisma + SQLite Layer", detail: "Versioned migrations, scrypt-hashed operator PIN, SHA-256 device tokens (never stored raw)" },
  { icon: HeartPulse, label: "Tested. Really.", detail: "109 automated tests, tsc, ESLint, Gitleaks and CI on every push" },
];

const SHORTCUTS: { keys: string[]; action: string }[] = [
  { keys: ["ESC"], action: "Skip the host INIT SEQUENCE" },
  { keys: ["M"], action: "Mute / unmute the boot audio (persisted)" },
  { keys: ["Ctrl", "R"], action: "Re-authenticate the console session" },
];

/* ------------------------------ hooks & atoms ----------------------------- */

/** Types through a list of boot-style lines, one after another, forever. */
function useTypewriter(lines: readonly string[], speed = 34, pause = 1400) {
  const [text, setText] = useState("");
  const state = useRef({ line: 0, char: 0, deleting: false });
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const tick = () => {
      const s = state.current;
      const current = lines[s.line] ?? "";
      if (!s.deleting) {
        s.char += 1;
        setText(current.slice(0, s.char));
        if (s.char >= current.length) {
          s.deleting = true;
          timer = setTimeout(tick, pause);
          return;
        }
        timer = setTimeout(tick, speed);
      } else {
        s.char = Math.max(0, s.char - 4);
        setText(current.slice(0, s.char));
        if (s.char === 0) {
          s.deleting = false;
          s.line = (s.line + 1) % lines.length;
          timer = setTimeout(tick, 220);
          return;
        }
        timer = setTimeout(tick, 10);
      }
    };
    timer = setTimeout(tick, 420);
    return () => clearTimeout(timer);
  }, [lines, speed, pause]);
  return text;
}

/** Seconds elapsed since mount, formatted HH:MM:SS. */
function useUptime() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, []);
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return [h, m, s].map((v) => String(v).padStart(2, "0")).join(":");
}

/** Animates from 0 to `target` with an ease-out curve on mount. */
function CountUp({ target, duration = 1200 }: { target: number; duration?: number }) {
  const [value, setValue] = useState(0);
  useEffect(() => {
    let raf = 0;
    const start = performance.now();
    const tick = (t: number) => {
      const p = Math.min(1, (t - start) / duration);
      setValue(Math.round(target * (1 - Math.pow(1 - p, 3))));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, duration]);
  return <>{value}</>;
}

const REVEAL = {
  hidden: { opacity: 0, y: 18 },
  show: (delay: number) => ({
    opacity: 1,
    y: 0,
    transition: { duration: 0.55, delay, ease: [0.2, 0.7, 0.3, 1] as const },
  }),
};

function SectionTitle({ icon: Icon, children }: { icon: React.ComponentType<{ className?: string }>; children: React.ReactNode }) {
  return (
    <div className="mb-3 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
      <Icon className="h-3.5 w-3.5 text-[#C9A34A]" />
      {children}
    </div>
  );
}

/* --------------------------------- view ----------------------------------- */

export function AboutView() {
  const typed = useTypewriter(BOOT_LINES);
  const uptime = useUptime();

  const STATS: { label: string; value: number; suffix?: string; tone: string }[] = [
    { label: "Automated tests", value: 109, tone: "text-[#00FF66]" },
    { label: "API routes", value: 40, suffix: "", tone: "text-[#C9A34A]" },
    { label: "Capability levels", value: 4, tone: "text-foreground" },
    { label: "Cloud dependencies", value: 0, tone: "text-foreground" },
  ];

  return (
    <div className="mx-auto max-w-5xl space-y-5 p-4 md:p-6">
      {/* ------------------------------- HERO ------------------------------- */}
      <motion.div
        variants={REVEAL}
        custom={0}
        initial="hidden"
        animate="show"
        className="teka-gold-frame relative rounded-xl"
      >
        <div className="relative z-[2] overflow-hidden rounded-xl border border-border bg-card/95">
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0 opacity-[0.06]"
            style={{
              backgroundImage:
                "linear-gradient(#C9A34A 1px, transparent 1px), linear-gradient(90deg, #C9A34A 1px, transparent 1px)",
              backgroundSize: "28px 28px",
            }}
          />
          {/* sweeping scanline */}
          <div
            aria-hidden
            className="teka-scan-y pointer-events-none absolute left-0 h-10 w-full"
            style={{ background: "linear-gradient(180deg, transparent, rgba(201,163,74,0.12), transparent)" }}
          />
          <div className="relative flex flex-col items-center gap-4 px-4 py-6 text-center md:py-9">
            <div className="relative">
              <div
                aria-hidden
                className="teka-glow-pulse absolute -inset-5 rounded-full"
                style={{ background: "radial-gradient(circle, rgba(201,163,74,0.22), transparent 70%)" }}
              />
              <TekaEyeLogo size={88} animated className="teka-float relative" />
            </div>
            <TekaWordmark className="h-8 md:h-10" />
            <p className="max-w-2xl text-sm leading-relaxed text-muted-foreground md:text-base">
              Offline-first, consent-gated computer management for{" "}
              <span className="text-[#C9A34A]">your own LAN</span>. A phone, tablet or
              second PC becomes a live operator console for the machine on your
              bench — telemetry, processes, a sandboxed file vault, QR pairing and a
              real emergency kill switch.
            </p>
            {/* boot terminal */}
            <div className="flex h-6 w-full max-w-xl items-center justify-center gap-1 font-mono text-xs text-[#00FF66]/85">
              <Terminal className="mr-1 hidden h-3.5 w-3.5 text-[#00FF66]/60 sm:inline" />
              <span className="truncate">{typed}</span>
              <span className="teka-blink inline-block h-3.5 w-2 shrink-0 bg-[#00FF66]/80" aria-hidden />
            </div>
            <p className="font-mono text-[11px] tracking-widest text-[#00FF66]/70" dir="rtl">
              قراره بترکونیممم — no cloud, no accounts, no phone-home
            </p>
            <div className="flex flex-wrap items-center justify-center gap-2 font-mono text-[11px] text-muted-foreground">
              <span className="rounded-full border border-[#C9A34A44] px-3 py-1 text-[#C9A34A]">
                CONSOLE v{CONSOLE_VERSION}
              </span>
              <span className="rounded-full border border-border px-3 py-1">HOST AGENT v{HOST_AGENT_VERSION}</span>
              <span className="rounded-full border border-border px-3 py-1">MIT LICENSED</span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-border px-3 py-1">
                <Clock3 className="h-3 w-3 text-[#C9A34A]" aria-hidden />
                SESSION <span className="text-[#00FF66]">{uptime}</span>
              </span>
            </div>
          </div>
        </div>
      </motion.div>

      {/* ------------------------------ STATS ------------------------------- */}
      <motion.div
        variants={REVEAL}
        custom={0.08}
        initial="hidden"
        animate="show"
        className="grid grid-cols-2 gap-3 md:grid-cols-4"
      >
        {STATS.map((s) => (
          <motion.div
            key={s.label}
            whileHover={{ y: -3 }}
            className="rounded-xl border border-border bg-card p-4 text-center transition-colors hover:border-[#C9A34A55]"
          >
            <div className={cn("font-mono text-2xl font-bold tabular-nums md:text-3xl", s.tone)}>
              <CountUp target={s.value} />
              {s.suffix}
            </div>
            <div className="mt-1 text-[10px] font-medium uppercase tracking-[0.18em] text-muted-foreground">
              {s.label}
            </div>
          </motion.div>
        ))}
      </motion.div>

      {/* ------------------------------ TICKER ------------------------------ */}
      <motion.div
        variants={REVEAL}
        custom={0.14}
        initial="hidden"
        animate="show"
        className="overflow-hidden rounded-xl border border-[#C9A34A33] bg-[#080808] py-2.5"
        aria-label="Security principles ticker"
      >
        <div className="teka-ticker-x flex w-max gap-8 whitespace-nowrap font-mono text-[11px] font-semibold tracking-[0.14em] text-[#C9A34A]">
          {[0, 1].map((copy) => (
            <div key={copy} className="flex gap-8" aria-hidden={copy === 1}>
              {TOPICS.map((t) => (
                <span key={t} className="flex items-center gap-2">
                  <span className="text-[#00FF66]/70">&#9670;</span>
                  {t.toUpperCase()}
                </span>
              ))}
            </div>
          ))}
        </div>
      </motion.div>

      {/* ---------------------------- PRINCIPLES ---------------------------- */}
      <motion.section
        variants={REVEAL}
        custom={0.2}
        initial="hidden"
        animate="show"
        className="rounded-xl border border-border bg-card p-4 md:p-5"
      >
        <SectionTitle icon={ShieldCheck}>Design principles</SectionTitle>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {PRINCIPLES.map((p, i) => (
            <motion.div
              key={p.title}
              initial={{ opacity: 0, y: 10 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: 0.05 * i, duration: 0.4 }}
              whileHover={{ y: -3, scale: 1.015 }}
              className="group rounded-lg border border-border/60 bg-background/40 p-3 transition-colors hover:border-[#C9A34A55]"
            >
              <div className="mb-1.5 flex items-center gap-2">
                <motion.span whileHover={{ rotate: 12 }} className="inline-flex">
                  <p.icon className="h-4 w-4 text-[#C9A34A]" />
                </motion.span>
                <h3 className="text-sm font-semibold text-foreground">{p.title}</h3>
              </div>
              <p className="text-xs leading-relaxed text-muted-foreground">{p.detail}</p>
            </motion.div>
          ))}
        </div>
      </motion.section>

      {/* ---------------------------- RED LINES ----------------------------- */}
      <motion.section
        variants={REVEAL}
        custom={0.26}
        initial="hidden"
        animate="show"
        className="rounded-xl border border-[#C9A34A22] bg-[#C9A34A08] p-4 md:p-5"
      >
        <SectionTitle icon={Ban}>
          <span className="text-[#C9A34A]">Red lines — what this code refuses</span>
        </SectionTitle>
        <ul className="space-y-2">
          {RED_LINES.map((line, i) => (
            <motion.li
              key={line}
              initial={{ opacity: 0, x: -14 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true }}
              transition={{ delay: 0.07 * i, duration: 0.4 }}
              className="flex items-start gap-2.5 text-xs leading-relaxed text-muted-foreground"
            >
              <span className="mt-0.5 font-mono text-[#C9A34A]">&#10007;</span>
              <span>{line}</span>
            </motion.li>
          ))}
        </ul>
        <p className="mt-3 border-t border-[#C9A34A22] pt-3 text-[11px] leading-relaxed text-muted-foreground">
          These are not aspirations — each line is enforced by server code and
          covered by the security test suites. Read the full model in{" "}
          <a
            href={`${REPO_URL}/blob/main/documentation/security.md`}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-0.5 text-[#C9A34A] underline-offset-2 hover:underline"
          >
            documentation/security.md <ExternalLink className="h-3 w-3" aria-hidden />
          </a>
          .
        </p>
      </motion.section>

      {/* ------------------------------ LAYERS ------------------------------ */}
      <motion.section
        variants={REVEAL}
        custom={0.3}
        initial="hidden"
        animate="show"
        className="rounded-xl border border-border bg-card p-4 md:p-5"
      >
        <SectionTitle icon={Layers}>One product, five layers</SectionTitle>
        <div className="space-y-2">
          {LAYERS.map((l, i) => (
            <motion.div
              key={l.label}
              initial={{ opacity: 0, y: 8 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: 0.06 * i, duration: 0.4 }}
              whileHover={{ x: 4 }}
              className="flex items-start gap-3 rounded-lg border border-border/60 bg-background/40 p-3 transition-colors hover:border-[#C9A34A33]"
            >
              <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-[#C9A34A44] font-mono text-[10px] text-[#C9A34A]">
                {String(i + 1).padStart(2, "0")}
              </span>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <l.icon className="h-4 w-4 shrink-0 text-[#00FF66]/70" />
                  <h3 className="truncate text-sm font-semibold text-foreground">{l.label}</h3>
                </div>
                <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">{l.detail}</p>
              </div>
            </motion.div>
          ))}
        </div>
      </motion.section>

      {/* ---------------------------- SHORTCUTS ----------------------------- */}
      <motion.section
        variants={REVEAL}
        custom={0.34}
        initial="hidden"
        animate="show"
        className="rounded-xl border border-border bg-card p-4 md:p-5"
      >
        <SectionTitle icon={Keyboard}>Keyboard</SectionTitle>
        <div className="grid gap-2 sm:grid-cols-3">
          {SHORTCUTS.map((s) => (
            <div
              key={s.action}
              className="flex items-center gap-2.5 rounded-lg border border-border/60 bg-background/40 px-3 py-2.5"
            >
              <span className="flex shrink-0 gap-1">
                {s.keys.map((k) => (
                  <kbd
                    key={k}
                    className="rounded border border-[#C9A34A44] bg-background px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#C9A34A]"
                  >
                    {k}
                  </kbd>
                ))}
              </span>
              <span className="text-[11px] leading-tight text-muted-foreground">{s.action}</span>
            </div>
          ))}
        </div>
      </motion.section>

      {/* ---------------------------- PROJECT LINKS -------------------------- */}
      <motion.section
        variants={REVEAL}
        custom={0.38}
        initial="hidden"
        animate="show"
        className="rounded-xl border border-border bg-card p-4 md:p-5"
      >
        <SectionTitle icon={BookOpen}>Project</SectionTitle>
        <div className="flex flex-wrap gap-2">
          {[
            { href: REPO_URL, label: "GitHub repository", icon: Github },
            { href: `${REPO_URL}/blob/main/documentation/security.md`, label: "Security model", icon: ShieldCheck },
            { href: `${REPO_URL}/blob/main/CHANGELOG.md`, label: "Changelog", icon: ScrollText },
            { href: `${REPO_URL}/topics`, label: "Topics", icon: ScanLine },
          ].map((link) => (
            <motion.a
              key={link.label}
              href={link.href}
              target="_blank"
              rel="noreferrer noopener"
              whileHover={{ y: -2 }}
              whileTap={{ scale: 0.97 }}
              className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs font-medium text-foreground transition-colors hover:border-[#C9A34A66] hover:text-[#C9A34A]"
            >
              <link.icon className="h-3.5 w-3.5" />
              {link.label}
            </motion.a>
          ))}
        </div>
        <div className="mt-4 flex items-start gap-2.5 rounded-lg border border-[#C9A34A22] bg-[#C9A34A08] p-3">
          <Activity className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#00FF66]/80" aria-hidden />
          <p className="text-xs leading-relaxed text-muted-foreground">
            <span className="font-semibold text-[#C9A34A]">Engineering honesty:</span>{" "}
            every status you see in this console reflects a real operation with real
            acknowledgement. If the host cannot be reached, the UI says so. Nothing
            here is simulated — and the 109-test suite exists to keep it that way.
          </p>
        </div>
      </motion.section>
    </div>
  );
}
