"use client";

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

const LAYERS: { icon: React.ComponentType<{ className?: string }>; label: string; detail: string }[] = [
  { icon: MonitorPlay, label: "PySide6 Desktop Host", detail: "Cinematic INIT SEQUENCE + consent-gated capture/input engines (Windows)" },
  { icon: Server, label: "FastAPI Host Agent", detail: "Capability-matrix authorization, device registry, hash-chained audit, vault (port 8787)" },
  { icon: KeyRound, label: "Next.js 16 Control Center", detail: "Operator-gated PWA console: dashboard, monitor, processes, vault, pairing, kill switch" },
  { icon: FileLock2, label: "Prisma + SQLite Layer", detail: "Versioned migrations, scrypt-hashed operator PIN, SHA-256 device tokens (never stored raw)" },
  { icon: HeartPulse, label: "Tested. Really.", detail: "69+ Python security/unit tests, TypeScript vault security tests, tsc, ESLint, CI on every push" },
];

function Card({
  className,
  style,
  children,
}: {
  className?: string;
  style?: React.CSSProperties;
  children: React.ReactNode;
}) {
  return (
    <div
      style={style}
      className={cn(
        "rounded-xl border border-border bg-card p-4 transition-colors hover:border-[#C9A34A33] md:p-5",
        className
      )}
    >
      {children}
    </div>
  );
}

function SectionTitle({ icon: Icon, children }: { icon: React.ComponentType<{ className?: string }>; children: React.ReactNode }) {
  return (
    <div className="mb-3 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
      <Icon className="h-3.5 w-3.5 text-[#C9A34A]" />
      {children}
    </div>
  );
}

export function AboutView() {
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-4 md:p-6">
      {/* Hero */}
      <Card className="teka-about-rise relative overflow-hidden">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-[0.07]"
          style={{
            backgroundImage:
              "linear-gradient(#C9A34A 1px, transparent 1px), linear-gradient(90deg, #C9A34A 1px, transparent 1px)",
            backgroundSize: "28px 28px",
          }}
        />
        <div className="relative flex flex-col items-center gap-4 py-6 text-center md:py-10">
          <TekaEyeLogo size={88} />
          <TekaWordmark className="h-8 md:h-10" />
          <p className="max-w-2xl text-sm leading-relaxed text-muted-foreground md:text-base">
            Offline-first, consent-gated computer management for{" "}
            <span className="text-[#C9A34A]">your own LAN</span>. A phone, tablet or
            second PC becomes a live operator console for the machine on your
            bench — telemetry, processes, a sandboxed file vault, QR pairing and a
            real emergency kill switch.
          </p>
          <p className="font-mono text-xs tracking-widest text-[#00FF66]/80" dir="rtl">
            قراره بترکونیممم — no cloud, no accounts, no phone-home
          </p>
          <div className="flex flex-wrap items-center justify-center gap-2 font-mono text-[11px] text-muted-foreground">
            <span className="rounded-full border border-[#C9A34A44] px-3 py-1 text-[#C9A34A]">
              CONSOLE v{CONSOLE_VERSION}
            </span>
            <span className="rounded-full border border-border px-3 py-1">HOST AGENT v{HOST_AGENT_VERSION}</span>
            <span className="rounded-full border border-border px-3 py-1">MIT LICENSED</span>
          </div>
        </div>
      </Card>

      {/* Principles */}
      <Card className="teka-about-rise" style={{ animationDelay: "80ms" }}>
        <SectionTitle icon={ShieldCheck}>Design principles</SectionTitle>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {PRINCIPLES.map((p) => (
            <div
              key={p.title}
              className="group rounded-lg border border-border/60 bg-background/40 p-3 transition-colors hover:border-[#C9A34A33]"
            >
              <div className="mb-1.5 flex items-center gap-2">
                <p.icon className="h-4 w-4 text-[#C9A34A] transition-transform group-hover:scale-110" />
                <h3 className="text-sm font-semibold text-foreground">{p.title}</h3>
              </div>
              <p className="text-xs leading-relaxed text-muted-foreground">{p.detail}</p>
            </div>
          ))}
        </div>
      </Card>

      {/* Architecture layers */}
      <Card className="teka-about-rise" style={{ animationDelay: "160ms" }}>
        <SectionTitle icon={Server}>One product, four layers</SectionTitle>
        <div className="space-y-2">
          {LAYERS.map((l, i) => (
            <div
              key={l.label}
              className="flex items-start gap-3 rounded-lg border border-border/60 bg-background/40 p-3"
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
            </div>
          ))}
        </div>
      </Card>

      {/* Topics */}
      <Card className="teka-about-rise" style={{ animationDelay: "240ms" }}>
        <SectionTitle icon={ScanLine}>Topics</SectionTitle>
        <div className="flex flex-wrap gap-2">
          {TOPICS.map((t) => (
            <a
              key={t}
              href={`${REPO_URL}/topics`}
              target="_blank"
              rel="noreferrer noopener"
              className="rounded-full border border-border bg-background/50 px-3 py-1 font-mono text-[11px] text-muted-foreground transition-colors hover:border-[#C9A34A66] hover:text-[#C9A34A]"
            >
              #{t}
            </a>
          ))}
        </div>
      </Card>

      {/* Links + honesty note */}
      <Card className="teka-about-rise" style={{ animationDelay: "320ms" }}>
        <SectionTitle icon={BookOpen}>Project</SectionTitle>
        <div className="flex flex-wrap gap-2">
          <a
            href={REPO_URL}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs font-medium text-foreground transition-colors hover:border-[#C9A34A66] hover:text-[#C9A34A]"
          >
            <Github className="h-3.5 w-3.5" /> GitHub repository
          </a>
          <a
            href={`${REPO_URL}/blob/main/documentation/security.md`}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs font-medium text-foreground transition-colors hover:border-[#C9A34A66] hover:text-[#C9A34A]"
          >
            <ShieldCheck className="h-3.5 w-3.5" /> Security model
          </a>
          <a
            href={`${REPO_URL}/blob/main/CHANGELOG.md`}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs font-medium text-foreground transition-colors hover:border-[#C9A34A66] hover:text-[#C9A34A]"
          >
            <ScrollText className="h-3.5 w-3.5" /> Changelog
          </a>
        </div>
        <div className="mt-4 rounded-lg border border-[#C9A34A22] bg-[#C9A34A08] p-3">
          <p className="text-xs leading-relaxed text-muted-foreground">
            <span className="font-semibold text-[#C9A34A]">Engineering honesty:</span>{" "}
            every status you see in this console reflects a real operation with real
            acknowledgement. If the host cannot be reached, the UI says so. Nothing
            here is simulated — and the test suite exists to keep it that way.
          </p>
        </div>
      </Card>
    </div>
  );
}
