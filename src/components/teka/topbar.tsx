"use client";

import { useState } from "react";
import { toast } from "sonner";
import { ShieldAlert, MonitorSmartphone } from "lucide-react";
import { MobileNav } from "./sidebar";
import { Pill, StatusDot } from "./status";
import { useTekaStore, broadcastRefresh } from "@/lib/teka/store";
import { VIEW_TITLES } from "@/lib/teka/store";
import { apiPost, usePolling } from "@/lib/teka/api";
import type { DevicesResponse, MetricsSnapshot } from "@/lib/teka/types";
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
import { Button } from "@/components/ui/button";

export function Topbar() {
  const { view } = useTekaStore();
  const [stopping, setStopping] = useState(false);

  const { data: metrics } = usePolling<MetricsSnapshot>("/api/system/metrics", 6000);
  const { data: deviceData } = usePolling<DevicesResponse>("/api/devices", 4000);

  const activeSessions = deviceData?.sessions.length ?? 0;
  const hostname = metrics?.host.hostname ?? "";
  const agentOnline = metrics?.host.agentStatus === "ONLINE";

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
        description: `No host acknowledgement (${e instanceof Error ? e.message : "request failed"}). Console-side sessions were ended and the CRITICAL event audited. Is the Python host running?`,
      });
      broadcastRefresh();
    } finally {
      setStopping(false);
    }
  };

  return (
    <header className="sticky top-0 z-40 flex h-14 items-center justify-between gap-3 border-b border-border bg-[#0A0A0A]/90 px-4 backdrop-blur md:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <MobileNav />
        <h1 className="truncate text-sm font-semibold tracking-wide text-foreground">
          {VIEW_TITLES[view]}
        </h1>
        {hostname && (
          <span className="hidden items-center gap-1.5 rounded-md border border-border bg-card px-2 py-1 font-mono text-[10px] text-muted-foreground md:inline-flex">
            <MonitorSmartphone className="h-3 w-3 text-[#C9A34A]" />
            {hostname}
          </span>
        )}
      </div>

      <div className="flex items-center gap-2">
        <span className="hidden sm:block">
          <Pill tone="gold">
            <StatusDot tone="gold" pulse />
            Local network
          </Pill>
        </span>
        <span className="hidden md:block">
          <Pill tone={agentOnline ? "ok" : "dim"}>
            Host agent {agentOnline ? "online" : "offline"}
          </Pill>
        </span>
        <Pill tone={activeSessions > 0 ? "ok" : "dim"}>
          {activeSessions} session{activeSessions === 1 ? "" : "s"}
        </Pill>

        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button
              variant="outline"
              size="sm"
              className="h-9 gap-2 border-[#D9534F66] bg-[#D9534F0D] text-[#D9534F] hover:bg-[#D9534F1A] hover:text-[#D9534F]"
              aria-label="Emergency disconnect"
            >
              <ShieldAlert className="h-4 w-4" />
              <span className="hidden text-xs font-semibold tracking-wide sm:inline">
                Emergency disconnect
              </span>
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent className="border-border bg-popover">
            <AlertDialogHeader>
              <AlertDialogTitle>Terminate all remote sessions?</AlertDialogTitle>
              <AlertDialogDescription>
                This immediately ends every active session, sets all devices offline and
                writes a CRITICAL entry to the audit log. Paired devices keep their
                registration but must be reconnected by you.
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
      </div>
    </header>
  );
}
