"use client";

import { useMemo, useState } from "react";
import { toast } from "sonner";
import {
  ShieldCheck,
  ShieldAlert,
  ScrollText,
  Square,
  Search,
  Lock,
  KeyRound,
  Gauge,
  FolderLock,
  Eye,
  Radio,
  ClipboardCheck,
} from "lucide-react";
import { apiPost, usePolling } from "@/lib/teka/api";
import { broadcastRefresh } from "@/lib/teka/store";
import { fmtDateTime } from "@/lib/teka/format";
import type { AuditEntry, DevicesResponse } from "@/lib/teka/types";
import { SeverityBadge, StatusDot } from "../status";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { cn } from "@/lib/utils";

const POSTURE: { icon: React.ComponentType<{ className?: string }>; title: string; detail: string }[] = [
  {
    icon: KeyRound,
    title: "Device pairing",
    detail: "One-time TEKA codes, 10-minute expiry, atomically burned on claim — host approval mandatory",
  },
  {
    icon: Lock,
    title: "Session tokens",
    detail: "256-bit tokens, stored only as SHA-256 hashes, constant-time verification, 1-hour session expiry",
  },
  {
    icon: Gauge,
    title: "Rate limiting",
    detail: "Fixed-window limits on every sensitive endpoint — spoofed forwarding headers buy nothing",
  },
  {
    icon: FolderLock,
    title: "File vault sandbox",
    detail: "Realpath containment (symlink escapes rejected), reserved-name guard, exclusive-write uploads",
  },
  {
    icon: ShieldCheck,
    title: "Protected processes",
    detail: "A server-owned protected list refuses termination — the request body carries no override",
  },
  {
    icon: Eye,
    title: "Visible sessions only",
    detail: "Every session is listed live below; capture and input re-validate the session on every frame and event",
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
        "rounded-xl border border-border bg-card p-4 md:p-5",
        className
      )}
    >
      {children}
    </div>
  );
}

interface ValidationCheckDto {
  name: string;
  status: "PASS" | "FAIL" | "SKIP";
  detail: string;
}

interface ValidationScenarioDto {
  id: string;
  title: string;
  verdict: string;
  passed: number;
  failed: number;
  skipped: number;
  total: number;
}

interface ValidationReportDto {
  generated_at: string;
  platform: string;
  host_version: string;
  verdict: string;
  totals: { passed: number; failed: number; skipped: number; total: number };
  scenarios: ValidationScenarioDto[];
}

function ValidationCard() {
  const { data, error } = usePolling<
    { available: boolean; report?: ValidationReportDto; reason?: string; message?: string }
  >("/api/validation", 30000);

  const report = data?.available ? data.report : undefined;
  const verdict = report?.verdict;
  const verdictColor =
    verdict === "PASS"
      ? "border-[#5BBF8355] bg-[#5BBF830D] text-[#5BBF83]"
      : verdict === "FAIL"
        ? "border-[#D9534F55] bg-[#D9534F0D] text-[#D9534F]"
        : "border-border bg-white/[0.02] text-muted-foreground";

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
          <ClipboardCheck className="h-4 w-4 text-[#C9A34A]" />
          Real environment validation
        </div>
        {report && (
          <span
            className={cn(
              "ml-auto rounded-full border px-2.5 py-0.5 text-[10px] font-bold tracking-[0.15em]",
              verdictColor
            )}
          >
            {verdict === "PASS" ? "VERIFIED" : verdict === "FAIL" ? "FAILED" : verdict} · {report.totals.passed}/{report.totals.total}
          </span>
        )}
      </div>

      {error && !data ? (
        <p className="mt-3 text-xs text-muted-foreground">Validation report unavailable — {error}</p>
      ) : !report ? (
        <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
          {data?.message ??
            "No validation report yet. Run: python3 validation/run_validation.py (or the Windows driver on a real machine)."}
        </p>
      ) : (
        <>
          <div className="mt-3 grid gap-2 md:grid-cols-2 lg:grid-cols-3">
            {report.scenarios.map((s) => (
              <div key={s.id} className="rounded-lg border border-border bg-white/[0.02] p-3">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[11px] font-bold tracking-wider text-[#C9A34A]">{s.id}</span>
                  <span
                    className={cn(
                      "rounded-full border px-2 py-0.5 text-[9px] font-bold tracking-wider",
                      s.failed > 0
                        ? "border-[#D9534F55] bg-[#D9534F0D] text-[#D9534F]"
                        : s.skipped > 0
                          ? "border-[#C9A34A55] bg-[#C9A34A0D] text-[#C9A34A]"
                          : "border-[#5BBF8355] bg-[#5BBF830D] text-[#5BBF83]"
                    )}
                  >
                    {s.failed > 0 ? "FAIL" : s.skipped > 0 ? `PASS·${s.skipped} SKIP` : "PASS"}
                  </span>
                  <span className="ml-auto font-mono text-[10px] text-muted-foreground">
                    {s.passed}/{s.total}
                  </span>
                </div>
                <p className="mt-1.5 text-xs leading-snug text-muted-foreground">{s.title}</p>
              </div>
            ))}
          </div>
          <p className="mt-3 text-[11px] leading-relaxed text-muted-foreground/80">
            Verified {fmtDateTime(report.generated_at)} on {report.platform}. Crash recovery, audit
            chain integrity, TLS, emergency-stop error paths and resource limits — every check ran
            against the real host process. Skipped checks are reported honestly, never counted as
            success; re-run them where the missing prerequisite exists (validation/windows).
          </p>
        </>
      )}
    </Card>
  );
}

export function SecurityView() {
  const [severity, setSeverity] = useState("ALL");
  const [category, setCategory] = useState("ALL");
  const [query, setQuery] = useState("");
  const [stopping, setStopping] = useState(false);

  const { data: auditData, error } = usePolling<{ events: AuditEntry[] }>(
    `/api/audit?limit=200${severity !== "ALL" ? `&severity=${severity}` : ""}${
      category !== "ALL" ? `&category=${category}` : ""
    }`,
    5000
  );
  const { data: devData } = usePolling<DevicesResponse>("/api/devices", 4000);

  const events = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return auditData?.events ?? [];
    return (auditData?.events ?? []).filter((e) =>
      e.message.toLowerCase().includes(q) || e.category.toLowerCase().includes(q)
    );
  }, [auditData, query]);

  const emergencyStop = async () => {
    setStopping(true);
    try {
      const res = await apiPost<{
        ok: boolean;
        host: Record<string, unknown> | { error: string };
        local: { endedSessions: number; devicesOffline: number; pairingCodesBurned: number };
      }>("/api/security/emergency-stop");
      const local = res.local;
      const hostPart = res.ok
        ? `Host acknowledged: ${String((res.host as Record<string, unknown>).stopped_sessions)} host session(s) terminated`
        : "Host NOT confirmed";
      toast[res.ok ? "error" : "warning"](
        res.ok ? "Emergency disconnect acknowledged by host" : "LOCAL teardown applied — host not confirmed",
        {
          description: `${hostPart}. Console: ${local.endedSessions} session(s) ended, ${local.pairingCodesBurned} pairing code(s) burned, ${local.devicesOffline} device(s) offline. Logged as CRITICAL.`,
        }
      );
      broadcastRefresh();
    } catch (e) {
      toast.warning("Local teardown applied — host not confirmed", {
        description: `The Control Center could not get a host acknowledgement (${
          e instanceof Error ? e.message : "request failed"
        }). Console-side sessions were still ended and the CRITICAL event audited. Is the Python host running?`,
      });
      broadcastRefresh();
    } finally {
      setStopping(false);
    }
  };

  const endSession = async (id: string, name: string) => {
    try {
      await apiPost(`/api/sessions/${id}/stop`);
      toast.success(`Session ended for ${name}`);
      broadcastRefresh();
    } catch (e) {
      toast.error("Could not end session", {
        description: e instanceof Error ? e.message : "Request failed",
      });
    }
  };

  const sessions = devData?.sessions ?? [];

  return (
    <div className="space-y-4">
      {/* Emergency + active sessions */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="border-[#D9534F44]">
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-[#D9534F]">
            <ShieldAlert className="h-4 w-4" />
            Emergency disconnect
          </div>
          <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
            Ends every active console session, marks devices offline, burns unconsumed pairing
            codes and asks the Python host to run its kill switch (its acknowledgement is
            reported in the result). Use this if anything looks wrong.
          </p>
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button
                className="mt-3 w-full bg-[#D9534F] font-semibold text-white hover:bg-[#c2453f]"
                aria-label="Emergency disconnect all sessions"
              >
                Disconnect everything now
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent className="border-border bg-popover">
              <AlertDialogHeader>
                <AlertDialogTitle>Terminate all remote sessions?</AlertDialogTitle>
                <AlertDialogDescription>
                  This ends every active console session, burns unconsumed pairing codes and
                  forwards the kill switch to the Python host — the result will tell you
                  whether the host acknowledged. The action is logged as CRITICAL.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction
                  onClick={emergencyStop}
                  disabled={stopping}
                  className="bg-[#D9534F] text-white hover:bg-[#c2453f]"
                >
                  {stopping ? "Terminating..." : "Disconnect everything"}
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </Card>

        <Card className="lg:col-span-2">
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
            <Radio className="h-4 w-4 text-[#5BBF83]" />
            Active remote sessions ({sessions.length})
          </div>
          <div className="mt-3 max-h-44 space-y-2 overflow-y-auto pr-1">
            {sessions.length === 0 ? (
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <StatusDot tone="ok" />
                No remote sessions are active. The host is yours alone right now.
              </p>
            ) : (
              sessions.map((s) => (
                <div
                  key={s.id}
                  className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-white/[0.02] px-3 py-2.5"
                >
                  <StatusDot tone="ok" pulse />
                  <span className="text-sm text-foreground">{s.deviceName}</span>
                  <span className="rounded-full border border-[#C9A34A44] bg-[#C9A34A0D] px-2 py-0.5 text-[10px] font-medium tracking-wider text-[#E8C878]">
                    {s.kind}
                  </span>
                  <span className="ml-auto font-mono text-[11px] text-muted-foreground">
                    since {fmtDateTime(s.startedAt)}
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-8 border-[#D9534F55] text-[#D9534F] hover:bg-[#D9534F1A] hover:text-[#D9534F]"
                    onClick={() => endSession(s.id, s.deviceName)}
                  >
                    <Square className="h-3.5 w-3.5" />
                    End
                  </Button>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>

      {/* Security posture */}
      <Card>
        <div className="mb-3 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
          <ShieldCheck className="h-4 w-4 text-[#5BBF83]" />
          Security posture
        </div>
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {POSTURE.map(({ icon: Icon, title, detail }) => (
            <div
              key={title}
              className="rounded-lg border border-border bg-white/[0.02] p-3.5"
            >
              <div className="flex items-center gap-2">
                <Icon className="h-4 w-4 text-[#C9A34A]" />
                <span className="text-sm font-medium text-foreground">{title}</span>
                <span className="ml-auto rounded-full border border-[#C9A34A33] bg-[#C9A34A0D] px-2 py-0.5 text-[9px] font-medium tracking-[0.15em] text-[#C9A34A]">
                  BY DESIGN
                </span>
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                {detail}
              </p>
            </div>
          ))}
        </div>
        <p className="mt-3 text-[11px] leading-relaxed text-muted-foreground/80">
          These are enforced design properties (server-side code + test suites), not live probes.
          Transport note: TLS is opt-in on the host (TEKA_EYE_TLS_CERT/KEY) and at the hardened
          proxy (deploy/caddy.production); the loopback default keeps the plaintext surface local.
          TEKA EYE never implements keylogging, covert capture or concealed access — see
          documentation/security.md for the claim-by-claim audit.
        </p>
      </Card>

      {/* Real environment validation (latest harness verdict) */}
      <ValidationCard />

      {/* Audit log */}
      <Card>
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
            <ScrollText className="h-4 w-4 text-[#C9A34A]" />
            Audit trail
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Select value={severity} onValueChange={setSeverity}>
              <SelectTrigger className="h-9 w-[130px] border-border bg-card text-xs" aria-label="Filter by severity">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="border-border bg-popover">
                <SelectItem value="ALL">All severities</SelectItem>
                <SelectItem value="INFO">Info</SelectItem>
                <SelectItem value="WARN">Warning</SelectItem>
                <SelectItem value="CRITICAL">Critical</SelectItem>
              </SelectContent>
            </Select>
            <Select value={category} onValueChange={setCategory}>
              <SelectTrigger className="h-9 w-[130px] border-border bg-card text-xs" aria-label="Filter by category">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="border-border bg-popover">
                {["ALL", "SYSTEM", "DEVICE", "SESSION", "FILE", "PROCESS", "SECURITY"].map((c) => (
                  <SelectItem key={c} value={c}>
                    {c === "ALL" ? "All categories" : c}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <div className="relative w-44">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search messages..."
                className="border-border bg-card pl-9"
                aria-label="Search audit messages"
              />
            </div>
          </div>
        </div>

        <div className="mt-3 max-h-[520px] overflow-y-auto rounded-lg border border-border">
          {error && !auditData ? (
            <div className="p-4 text-sm text-[#D9534F]">Audit stream unavailable — {error}</div>
          ) : !auditData ? (
            <div className="space-y-2 p-3">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton key={i} className="h-10 bg-white/5" />
              ))}
            </div>
          ) : events.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <ScrollText className="h-7 w-7 text-muted-foreground/40" />
              <p className="mt-2 text-sm text-muted-foreground">
                No audit entries match the current filters.
              </p>
            </div>
          ) : (
            events.map((e) => (
              <div
                key={e.id}
                className="flex flex-wrap items-center gap-3 border-b border-border/60 px-3 py-2.5 transition-colors last:border-0 hover:bg-white/[0.02]"
              >
                <SeverityBadge severity={e.severity} />
                <span className="font-mono text-[10px] tracking-wider text-muted-foreground">
                  {e.category}
                </span>
                {e.result === "denied" && (
                  <span className="rounded-full border border-[#D9534F55] bg-[#D9534F0D] px-2 py-0.5 text-[9px] font-semibold tracking-wider text-[#D9534F]">
                    DENIED
                  </span>
                )}
                {e.actor && (
                  <span className="rounded-full border border-border bg-white/[0.03] px-2 py-0.5 font-mono text-[10px] text-muted-foreground">
                    {e.actor}
                  </span>
                )}
                <span className="min-w-0 flex-1 text-xs leading-snug text-foreground/90">
                  {e.message}
                </span>
                <span className="font-mono text-[10px] text-muted-foreground/70">
                  {fmtDateTime(e.createdAt)}
                </span>
              </div>
            ))
          )}
        </div>
        <p className="mt-2 text-[11px] text-muted-foreground/80">
          Never logged: passwords, tokens, private keys or file contents. Entries are
          sanitized at write time and capped at 500 characters.
        </p>
      </Card>
    </div>
  );
}
