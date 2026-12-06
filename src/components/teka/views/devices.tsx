"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import {
  Monitor,
  Smartphone,
  Tablet,
  QrCode,
  RefreshCw,
  Plus,
  ShieldCheck,
  UserCheck,
  UserX,
  Play,
  Square,
  Trash2,
  Clock,
  Wifi,
  WifiOff,
  ScanLine,
} from "lucide-react";
import { apiPost, apiPatch, usePolling } from "@/lib/teka/api";
import { broadcastRefresh } from "@/lib/teka/store";
import { fmtDateTime } from "@/lib/teka/format";
import type {
  DeviceInfo,
  DevicesResponse,
  PairingInfo,
  SessionInfo,
} from "@/lib/teka/types";
import { Pill, StatusDot } from "../status";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";

const DEVICE_ICON: Record<string, React.ComponentType<{ className?: string }>> = {
  WINDOWS: Monitor,
  ANDROID: Smartphone,
  IPHONE: Smartphone,
  TABLET: Tablet,
};

function DeviceIcon({ type, className }: { type: string; className?: string }) {
  const Icon = DEVICE_ICON[type] ?? Monitor;
  return <Icon className={className} />;
}

export function DevicesView() {
  const { data, error, loading } = usePolling<DevicesResponse>("/api/devices", 4000);
  const [pairing, setPairing] = useState<PairingInfo | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [simOpen, setSimOpen] = useState(false);
  const [simName, setSimName] = useState("");
  const [simType, setSimType] = useState("ANDROID");
  const [approveProfile, setApproveProfile] = useState("VIEWER");
  const [revokeTarget, setRevokeTarget] = useState<DeviceInfo | null>(null);
  const [sessionKind, setSessionKind] = useState<Record<string, string>>({});

  // Pairing code countdown
  usePairingCountdown(pairing, setPairing, setSecondsLeft);

  const generateCode = async () => {
    try {
      const info = await apiPost<PairingInfo>("/api/devices/pair/code");
      setPairing(info);
      setSecondsLeft(600);
    } catch (e) {
      toast.error("Could not generate pairing code", {
        description: e instanceof Error ? e.message : "Request failed",
      });
    }
  };

  const simulateClaim = async () => {
    if (!pairing) return;
    try {
      const res = await apiPost<{ deviceId: string }>("/api/devices/pair/claim", {
        code: pairing.code,
        name: simName.trim() || "Owner Phone",
        deviceType: simType,
      });
      toast.success("Device claimed the code", {
        description: `Registered as ${res.deviceId.slice(0, 10)}... — awaiting your approval.`,
      });
      setSimOpen(false);
      setPairing(null);
      broadcastRefresh();
    } catch (e) {
      toast.error("Claim refused", {
        description: e instanceof Error ? e.message : "Request failed",
      });
    }
  };

  const mutateDevice = async (
    id: string,
    action: string,
    profile?: string,
    okMsg?: string
  ) => {
    try {
      await apiPatch(`/api/devices/${id}`, { action, profile });
      if (okMsg) toast.success(okMsg);
      broadcastRefresh();
    } catch (e) {
      toast.error("Device update failed", {
        description: e instanceof Error ? e.message : "Request failed",
      });
    }
  };

  const startSession = async (d: DeviceInfo) => {
    const kind = sessionKind[d.id] ?? "VIEW";
    try {
      await apiPost("/api/sessions", { deviceId: d.id, kind });
      toast.success(`${kind} session started`, {
        description: `${d.name} — visible on the host and in the audit log.`,
      });
      broadcastRefresh();
    } catch (e) {
      toast.error("Session refused", {
        description: e instanceof Error ? e.message : "Request failed",
      });
    }
  };

  const stopSession = async (s: SessionInfo) => {
    try {
      await apiPost(`/api/sessions/${s.id}/stop`);
      toast.success(`Session ended for ${s.deviceName}`);
      broadcastRefresh();
    } catch (e) {
      toast.error("Could not end session", {
        description: e instanceof Error ? e.message : "Request failed",
      });
    }
  };

  if (loading && !data) {
    return (
      <div className="grid gap-4 md:grid-cols-2">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-40 rounded-xl bg-white/5" />
        ))}
      </div>
    );
  }
  if (error && !data) {
    return (
      <div className="rounded-xl border border-[#D9534F44] bg-card p-4 text-sm text-[#D9534F]">
        Device registry unreachable — {error}
      </div>
    );
  }

  const pending = data!.devices.filter((d) => d.status === "PENDING");
  const active = data!.devices.filter((d) => d.status === "APPROVED");
  const revoked = data!.devices.filter((d) => d.status === "REVOKED");

  return (
    <div className="space-y-6">
      {/* Pairing panel */}
      <div className="rounded-xl border border-border bg-card p-4 md:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
            <QrCode className="h-4 w-4 text-[#C9A34A]" />
            Pair a new device
          </div>
          <Button
            size="sm"
            onClick={generateCode}
            className="gap-2 bg-primary font-semibold text-primary-foreground hover:bg-[#d8b45e]"
          >
            <Plus className="h-4 w-4" />
            Generate pairing code
          </Button>
        </div>

        {pairing ? (
          <div className="mt-4 grid gap-5 md:grid-cols-[220px_1fr]">
            <div className="rounded-xl border border-border bg-white p-2">
              {/* QR served by the local API — dark modules on light surface */}
              <img
                src={pairing.qrUrl}
                alt={`Pairing QR code ${pairing.code}`}
                className="h-full w-full rounded-lg"
                width={220}
                height={220}
              />
            </div>
            <div className="space-y-3">
              <div>
                <div className="text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
                  One-time code
                </div>
                <div className="mt-1 font-mono text-2xl tracking-[0.18em] text-[#E8C878]">
                  {pairing.code}
                </div>
              </div>
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <Clock className="h-3.5 w-3.5" />
                Expires in{" "}
                <span className="font-mono text-foreground">
                  {Math.floor(secondsLeft / 60)}:
                  {String(secondsLeft % 60).padStart(2, "0")}
                </span>{" "}
                — single use
              </div>
              <p className="text-xs leading-relaxed text-muted-foreground">
                On the real deployment the phone scans the QR (or types the code) and
                requests pairing. The device stays <span className="text-foreground">PENDING</span> until
                you approve it here. Nothing connects automatically.
              </p>
              <Button
                variant="outline"
                size="sm"
                className="border-[#C9A34A55] bg-transparent text-[#E8C878] hover:bg-[#C9A34A1A] hover:text-[#E8C878]"
                onClick={() => setSimOpen(true)}
              >
                <ScanLine className="h-4 w-4" />
                Simulate device claiming this code (demo)
              </Button>
            </div>
          </div>
        ) : (
          <p className="mt-3 text-sm text-muted-foreground">
            Generate a code to let a phone, tablet or second PC request access. Codes
            expire after 10 minutes and can only be used once.
          </p>
        )}
      </div>

      {/* Pending approvals */}
      {pending.length > 0 && (
        <div className="rounded-xl border border-[#E8C87844] bg-[#E8C87808] p-4 md:p-5">
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-[#E8C878]">
            <UserCheck className="h-4 w-4" />
            Pending approvals ({pending.length})
          </div>
          <div className="mt-3 space-y-3">
            {pending.map((d) => (
              <div
                key={d.id}
                className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-card px-3 py-3"
              >
                <DeviceIcon type={d.deviceType} className="h-5 w-5 text-[#C9A34A]" />
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-foreground">{d.name}</div>
                  <div className="text-[11px] text-muted-foreground">
                    {d.deviceType} — requested {fmtDateTime(d.createdAt)}
                  </div>
                </div>
                <Select value={approveProfile} onValueChange={setApproveProfile}>
                  <SelectTrigger className="h-9 w-[150px] border-border bg-card text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="border-border bg-popover">
                    {["VIEWER", "OPERATOR", "CONTROLLER", "ADMIN"].map((p) => (
                      <SelectItem key={p} value={p}>
                        {p}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Button
                  size="sm"
                  className="bg-[#5BBF83] font-semibold text-[#0A0A0A] hover:bg-[#4aa871]"
                  onClick={async () => {
                    await mutateDevice(d.id, "approve", approveProfile, `${d.name} approved as ${approveProfile}`);
                  }}
                >
                  <ShieldCheck className="h-4 w-4" />
                  Approve
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  className="border-border text-muted-foreground hover:text-foreground"
                  onClick={() => mutateDevice(d.id, "reject", undefined, `${d.name} rejected`)}
                >
                  <UserX className="h-4 w-4" />
                  Reject
                </Button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Approved devices */}
      <div>
        <div className="mb-3 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
          Paired devices ({active.length})
        </div>
        {active.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border bg-card/50 p-10 text-center">
            <Monitor className="mx-auto h-8 w-8 text-muted-foreground/40" />
            <p className="mt-3 text-sm text-muted-foreground">
              No approved devices yet. Generate a pairing code above — nothing connects
              without your explicit approval.
            </p>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {active.map((d) => (
              <div
                key={d.id}
                className="rounded-xl border border-border bg-card p-4 transition-colors hover:border-[#C9A34A33]"
              >
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-border bg-white/[0.03]">
                      <DeviceIcon type={d.deviceType} className="h-5 w-5 text-[#C9A34A]" />
                    </div>
                    <div>
                      <div className="text-sm font-semibold text-foreground">{d.name}</div>
                      <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                        {d.connectionStatus === "ONLINE" ? (
                          <>
                            <Wifi className="h-3 w-3 text-[#5BBF83]" /> online
                          </>
                        ) : (
                          <>
                            <WifiOff className="h-3 w-3 text-muted-foreground" /> offline
                          </>
                        )}
                        {d.lastSeenAt && ` — last seen ${fmtDateTime(d.lastSeenAt)}`}
                      </div>
                    </div>
                  </div>
                  <Pill tone={d.connectionStatus === "ONLINE" ? "ok" : "dim"}>
                    <StatusDot tone={d.connectionStatus === "ONLINE" ? "ok" : "dim"} pulse={d.connectionStatus === "ONLINE"} />
                    {d.profile}
                  </Pill>
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <Select
                    value={sessionKind[d.id] ?? "VIEW"}
                    onValueChange={(v) =>
                      setSessionKind((s) => ({ ...s, [d.id]: v }))
                    }
                  >
                    <SelectTrigger className="h-8 w-[120px] border-border bg-card text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="border-border bg-popover">
                      <SelectItem value="VIEW">View session</SelectItem>
                      <SelectItem value="CONTROL">Control session</SelectItem>
                      <SelectItem value="FILES">Files session</SelectItem>
                    </SelectContent>
                  </Select>
                  {d.activeSessions > 0 ? (
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-8 border-[#D9534F55] text-[#D9534F] hover:bg-[#D9534F1A] hover:text-[#D9534F]"
                      onClick={() => {
                        const s = data!.sessions.find((x) => x.deviceId === d.id);
                        if (s) stopSession(s);
                      }}
                    >
                      <Square className="h-3.5 w-3.5" />
                      Stop session
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-8 border-border text-foreground hover:border-[#C9A34A55] hover:text-[#E8C878]"
                      onClick={() => startSession(d)}
                    >
                      <Play className="h-3.5 w-3.5" />
                      Start session
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-8 border-border text-muted-foreground hover:text-[#D9534F]"
                    onClick={() => setRevokeTarget(d)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Revoke
                  </Button>
                  {d.activeSessions > 0 && (
                    <Badge variant="outline" className="border-[#5BBF8344] font-mono text-[#5BBF83]">
                      {d.activeSessions} active
                    </Badge>
                  )}
                </div>
                <p className="mt-2 text-[10px] leading-relaxed text-muted-foreground/70">
                  Session start from this console is host-initiated and fully audited.
                  Real device sessions authenticate with a hashed bearer token.
                </p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Active sessions */}
      {data!.sessions.length > 0 && (
        <div className="rounded-xl border border-border bg-card p-4 md:p-5">
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
            <Play className="h-4 w-4 text-[#5BBF83]" />
            Active remote sessions ({data!.sessions.length}) — visible on the host
          </div>
          <div className="mt-3 space-y-2">
            {data!.sessions.map((s) => (
              <div
                key={s.id}
                className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-white/[0.02] px-3 py-2.5"
              >
                <StatusDot tone="ok" pulse />
                <DeviceIcon type={s.deviceType} className="h-4 w-4 text-[#C9A34A]" />
                <span className="text-sm text-foreground">{s.deviceName}</span>
                <Pill tone="gold">{s.kind}</Pill>
                <span className="ml-auto font-mono text-[11px] text-muted-foreground">
                  since {fmtDateTime(s.startedAt)}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  className="h-8 border-[#D9534F55] text-[#D9534F] hover:bg-[#D9534F1A] hover:text-[#D9534F]"
                  onClick={() => stopSession(s)}
                >
                  <Square className="h-3.5 w-3.5" />
                  End
                </Button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Revoked history */}
      {revoked.length > 0 && (
        <div className="text-xs text-muted-foreground">
          {revoked.length} revoked device{revoked.length === 1 ? "" : "s"} — access
          tokens are dead and sessions were terminated at revocation time.
        </div>
      )}

      {/* Simulate claim dialog */}
      <Dialog open={simOpen} onOpenChange={setSimOpen}>
        <DialogContent className="border-border bg-popover">
          <DialogHeader>
            <DialogTitle>Simulate a device claim (demo)</DialogTitle>
            <DialogDescription>
              This stands in for the real mobile client during development: it consumes
              the code exactly like a phone would and creates a pending pairing request.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <Input
              value={simName}
              onChange={(e) => setSimName(e.target.value)}
              placeholder="Device name (e.g. Teka Phone)"
              aria-label="Device name"
            />
            <Select value={simType} onValueChange={setSimType}>
              <SelectTrigger className="border-border bg-card" aria-label="Device type">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="border-border bg-popover">
                <SelectItem value="ANDROID">Android phone</SelectItem>
                <SelectItem value="IPHONE">iPhone</SelectItem>
                <SelectItem value="TABLET">Tablet</SelectItem>
                <SelectItem value="WINDOWS">Windows PC</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setSimOpen(false)}>
              Cancel
            </Button>
            <Button
              className="bg-primary font-semibold text-primary-foreground hover:bg-[#d8b45e]"
              onClick={simulateClaim}
            >
              Claim code
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Revoke confirm */}
      <AlertDialog open={!!revokeTarget} onOpenChange={(o) => !o && setRevokeTarget(null)}>
        <AlertDialogContent className="border-border bg-popover">
          <AlertDialogHeader>
            <AlertDialogTitle>Revoke {revokeTarget?.name}?</AlertDialogTitle>
            <AlertDialogDescription>
              The device loses access immediately, all of its active sessions are
              terminated and the revocation is logged as WARN. A revoked device must be
              re-paired with a fresh code to reconnect.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              className="bg-[#D9534F] text-white hover:bg-[#c2453f]"
              onClick={async () => {
                if (!revokeTarget) return;
                await mutateDevice(revokeTarget.id, "revoke", undefined, `${revokeTarget.name} revoked`);
                setRevokeTarget(null);
              }}
            >
              Revoke device
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

/** Local countdown tick for the pairing code expiry. */
function usePairingCountdown(
  pairing: PairingInfo | null,
  setPairing: (p: PairingInfo | null) => void,
  setSecondsLeft: (n: number) => void
) {
  useEffect(() => {
    if (!pairing) return;
    const t = setInterval(() => {
      const left = Math.max(
        0,
        Math.floor((new Date(pairing.expiresAt).getTime() - Date.now()) / 1000)
      );
      setSecondsLeft(left);
      if (left <= 0) {
        setPairing(null);
        toast.warning("Pairing code expired");
      }
    }, 1000);
    return () => clearInterval(t);
  }, [pairing]);
}
