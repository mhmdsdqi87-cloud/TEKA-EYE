"use client";

import { useCallback, useEffect, useState } from "react";
import { AnimatePresence } from "framer-motion";
import { Splash } from "@/components/teka/splash";
import { Sidebar } from "@/components/teka/sidebar";
import { Topbar } from "@/components/teka/topbar";
import { Footer } from "@/components/teka/footer";
import { DashboardView } from "@/components/teka/views/dashboard";
import { MonitorView } from "@/components/teka/views/monitor";
import { ProcessesView } from "@/components/teka/views/processes";
import { FilesView } from "@/components/teka/views/files";
import { DevicesView } from "@/components/teka/views/devices";
import { SecurityView } from "@/components/teka/views/security";
import { AboutView } from "@/components/teka/views/about";
import { OperatorGate } from "@/components/teka/operator-gate";
import { useTekaStore } from "@/lib/teka/store";

const VIEWS = {
  dashboard: DashboardView,
  monitor: MonitorView,
  processes: ProcessesView,
  files: FilesView,
  devices: DevicesView,
  security: SecurityView,
  about: AboutView,
} as const;

type GateState = "loading" | "setup" | "login" | "ready";

export default function Home() {
  const [booted, setBooted] = useState(false);
  const [gate, setGate] = useState<GateState>("loading");
  const { view } = useTekaStore();

  useEffect(() => {
    const t = setTimeout(() => setBooted(true), 2000);
    return () => clearTimeout(t);
  }, []);

  const checkGate = useCallback(async () => {
    try {
      const res = await fetch("/api/operator/status", { cache: "no-store" });
      const body = (await res.json()) as { configured: boolean; authenticated: boolean };
      if (body.authenticated) setGate("ready");
      else setGate(body.configured ? "login" : "setup");
    } catch {
      setGate("login"); // server unreachable: show the gate, views will error visibly
    }
  }, []);

  useEffect(() => {
    let alive = true;
    const run = async () => {
      try {
        const res = await fetch("/api/operator/status", { cache: "no-store" });
        const body = (await res.json()) as { configured: boolean; authenticated: boolean };
        if (!alive) return;
        if (body.authenticated) setGate("ready");
        else setGate(body.configured ? "login" : "setup");
      } catch {
        if (alive) setGate("login");
      }
    };
    void run();
    return () => {
      alive = false;
    };
  }, []);

  const ActiveView = VIEWS[view];

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <AnimatePresence>{!booted && <Splash key="splash" />}</AnimatePresence>

      {gate === "setup" && (
        <OperatorGate
          mode="setup"
          onSuccess={() => {
            setGate("ready");
            window.dispatchEvent(new Event("teka:refresh"));
          }}
        />
      )}
      {gate === "login" && (
        <OperatorGate
          mode="login"
          onSuccess={() => {
            setGate("ready");
            window.dispatchEvent(new Event("teka:refresh"));
          }}
        />
      )}
      {gate === "loading" && (
        <div className="fixed inset-0 z-40 bg-[#080808]" aria-hidden="true" />
      )}

      <div className="flex flex-1">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          <Topbar />
          <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-5 md:px-6 md:py-6">
            <div
              key={view}
              className="animate-in fade-in slide-in-from-bottom-2 duration-300"
            >
              <ActiveView />
            </div>
          </main>
        </div>
      </div>

      <Footer />
    </div>
  );
}
