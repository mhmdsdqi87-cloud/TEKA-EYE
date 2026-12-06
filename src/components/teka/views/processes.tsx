"use client";

import { Fragment, useMemo, useState } from "react";
import { toast } from "sonner";
import {
  RefreshCw,
  Search,
  Lock,
  ChevronDown,
  ChevronRight,
  Skull,
} from "lucide-react";
import { usePolling, apiPost } from "@/lib/teka/api";
import { broadcastRefresh } from "@/lib/teka/store";
import type { ProcessRow } from "@/lib/teka/types";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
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
import { cn } from "@/lib/utils";

type SortKey = "cpu" | "mem" | "pid" | "name";

function StatBadge({ value, tone }: { value: number; tone: string }) {
  return (
    <span className="font-mono text-xs" style={{ color: tone }}>
      {value.toFixed(1)}%
    </span>
  );
}

function tone(v: number): string {
  return v >= 50 ? "#D9534F" : v >= 25 ? "#E8C878" : "#929292";
}

export function ProcessesView() {
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [query, setQuery] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("cpu");
  const [sortDesc, setSortDesc] = useState(true);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [killTarget, setKillTarget] = useState<ProcessRow | null>(null);
  const [killing, setKilling] = useState(false);

  const { data, error, loading } = usePolling<{ processes: ProcessRow[]; count: number }>(
    "/api/system/processes",
    autoRefresh ? 3000 : 600_000
  );

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    let list = data?.processes ?? [];
    if (q) {
      list = list.filter(
        (p) =>
          p.name.toLowerCase().includes(q) ||
          p.user.toLowerCase().includes(q) ||
          String(p.pid).includes(q) ||
          p.args.toLowerCase().includes(q)
      );
    }
    const dir = sortDesc ? -1 : 1;
    return [...list].sort((a, b) => {
      switch (sortKey) {
        case "pid":
          return (a.pid - b.pid) * dir;
        case "name":
          return a.name.localeCompare(b.name) * dir;
        case "mem":
          return (a.mem - b.mem) * dir;
        default:
          return (a.cpu - b.cpu) * dir;
      }
    });
  }, [data, query, sortKey, sortDesc]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setSortDesc((d) => !d);
    else {
      setSortKey(key);
      setSortDesc(true);
    }
  };

  const terminate = async () => {
    if (!killTarget) return;
    setKilling(true);
    try {
      await apiPost("/api/system/processes/kill", { pid: killTarget.pid });
      toast.success(`Terminated ${killTarget.name} (PID ${killTarget.pid})`, {
        description: "The action was written to the audit log.",
      });
      broadcastRefresh();
    } catch (e) {
      toast.error("Termination refused", {
        description: e instanceof Error ? e.message : "Request failed",
      });
    } finally {
      setKilling(false);
      setKillTarget(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-md">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search name, PID, user or command..."
            className="pl-9 bg-card border-border"
            aria-label="Search processes"
          />
        </div>
        <div className="flex items-center gap-2 rounded-lg border border-border bg-card px-3 py-2">
          <span className="text-xs text-muted-foreground">Auto refresh</span>
          <Switch checked={autoRefresh} onCheckedChange={setAutoRefresh} aria-label="Toggle auto refresh" />
        </div>
        <Badge variant="outline" className="border-border font-mono text-muted-foreground">
          {rows.length} / {data?.count ?? 0} processes
        </Badge>
      </div>

      {error && !data && (
        <div className="rounded-xl border border-[#D9534F44] bg-card p-4 text-sm text-[#D9534F]">
          Process table unavailable — {error}
        </div>
      )}

      <div className="rounded-xl border border-border bg-card">
        {loading && !data ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="h-9 bg-white/5" />
            ))}
          </div>
        ) : (
          <div className="max-h-[560px] overflow-y-auto">
            <Table>
              <TableHeader className="sticky top-0 z-10 bg-card/95 backdrop-blur">
                <TableRow className="border-border hover:bg-transparent">
                  <TableHead className="w-8" />
                  <TableHead
                    className="cursor-pointer text-[10px] uppercase tracking-[0.14em] text-muted-foreground"
                    onClick={() => toggleSort("name")}
                  >
                    Name
                  </TableHead>
                  <TableHead
                    className="cursor-pointer text-[10px] uppercase tracking-[0.14em] text-muted-foreground"
                    onClick={() => toggleSort("pid")}
                  >
                    PID
                  </TableHead>
                  <TableHead className="hidden text-[10px] uppercase tracking-[0.14em] text-muted-foreground md:table-cell">
                    User
                  </TableHead>
                  <TableHead
                    className="cursor-pointer text-right text-[10px] uppercase tracking-[0.14em] text-muted-foreground"
                    onClick={() => toggleSort("cpu")}
                  >
                    CPU
                  </TableHead>
                  <TableHead
                    className="cursor-pointer text-right text-[10px] uppercase tracking-[0.14em] text-muted-foreground"
                    onClick={() => toggleSort("mem")}
                  >
                    MEM
                  </TableHead>
                  <TableHead className="hidden text-right text-[10px] uppercase tracking-[0.14em] text-muted-foreground lg:table-cell">
                    Uptime
                  </TableHead>
                  <TableHead className="text-right text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
                    Action
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((p) => (
                  <Fragment key={p.pid}>
                    <TableRow
                      key={p.pid}
                      className={cn(
                        "border-border/70 hover:bg-white/[0.02]",
                        expanded === p.pid && "bg-white/[0.03]"
                      )}
                    >
                      <TableCell className="w-8 px-2">
                        <button
                          aria-label={expanded === p.pid ? "Collapse details" : "Expand details"}
                          onClick={() => setExpanded(expanded === p.pid ? null : p.pid)}
                          className="text-muted-foreground hover:text-[#C9A34A]"
                        >
                          {expanded === p.pid ? (
                            <ChevronDown className="h-4 w-4" />
                          ) : (
                            <ChevronRight className="h-4 w-4" />
                          )}
                        </button>
                      </TableCell>
                      <TableCell className="max-w-[220px] md:max-w-[320px]">
                        <div className="truncate font-medium text-foreground" title={p.name}>
                          {p.name}
                        </div>
                      </TableCell>
                      <TableCell className="font-mono text-xs text-muted-foreground">
                        {p.pid}
                      </TableCell>
                      <TableCell className="hidden font-mono text-xs text-muted-foreground md:table-cell">
                        {p.user}
                      </TableCell>
                      <TableCell className="text-right">
                        <StatBadge value={p.cpu} tone={tone(p.cpu)} />
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs text-muted-foreground">
                        {p.mem.toFixed(1)}%
                      </TableCell>
                      <TableCell className="hidden text-right font-mono text-xs text-muted-foreground lg:table-cell">
                        {p.etime}
                      </TableCell>
                      <TableCell className="text-right">
                        {p.killable ? (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setKillTarget(p)}
                            className="h-8 gap-1.5 text-[#D9534F] hover:bg-[#D9534F1A] hover:text-[#D9534F]"
                            aria-label={`Terminate ${p.name}`}
                          >
                            <Skull className="h-3.5 w-3.5" />
                            Terminate
                          </Button>
                        ) : (
                          <span
                            className="inline-flex items-center gap-1 text-[10px] uppercase tracking-wider text-muted-foreground"
                            title="Protected system process"
                          >
                            <Lock className="h-3 w-3" />
                            Protected
                          </span>
                        )}
                      </TableCell>
                    </TableRow>
                    {expanded === p.pid && (
                      <TableRow className="border-border/70 hover:bg-transparent">
                        <TableCell colSpan={8} className="bg-white/[0.02] px-6 py-3">
                          <div className="grid gap-2 text-xs md:grid-cols-4">
                            <div>
                              <span className="text-muted-foreground">Command: </span>
                              <span className="font-mono break-all text-foreground/90">
                                {p.args}
                              </span>
                            </div>
                            <div>
                              <span className="text-muted-foreground">Parent PID: </span>
                              <span className="font-mono text-foreground/90">{p.ppid}</span>
                            </div>
                            <div>
                              <span className="text-muted-foreground">State: </span>
                              <span className="font-mono text-foreground/90">{p.stat}</span>
                            </div>
                            <div>
                              <span className="text-muted-foreground">Memory: </span>
                              <span className="font-mono text-foreground/90">
                                {p.mem.toFixed(2)}% of physical RAM
                              </span>
                            </div>
                          </div>
                        </TableCell>
                      </TableRow>
                    )}
                  </Fragment>
                ))}
                {rows.length === 0 && (
                  <TableRow className="border-border/70 hover:bg-transparent">
                    <TableCell colSpan={8} className="py-10 text-center text-sm text-muted-foreground">
                      No processes match "{query}".
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>
        )}
      </div>

      <p className="flex items-center gap-2 text-[11px] text-muted-foreground">
        <RefreshCw className={cn("h-3 w-3", autoRefresh && "animate-spin [animation-duration:3s]")} />
        Critical Windows/system processes are protected and cannot be terminated from
        TEKA EYE. Every termination is confirmed by you and recorded in the audit log.
      </p>

      <AlertDialog open={!!killTarget} onOpenChange={(o) => !o && setKillTarget(null)}>
        <AlertDialogContent className="border-border bg-popover">
          <AlertDialogHeader>
            <AlertDialogTitle>Terminate process?</AlertDialogTitle>
            <AlertDialogDescription>
              <span className="font-mono text-foreground">
                {killTarget?.name}
              </span>{" "}
              (PID {killTarget?.pid}) will receive SIGTERM and may close
              immediately. Unsaved work in this process can be lost.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={terminate}
              disabled={killing}
              className="bg-[#D9534F] text-white hover:bg-[#c2453f]"
            >
              {killing ? "Terminating..." : "Confirm termination"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
