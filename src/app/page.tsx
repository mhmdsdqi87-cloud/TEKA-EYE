"use client";

import { useEffect, useState } from "react";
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
import { useTekaStore } from "@/lib/teka/store";

const VIEWS = {
  dashboard: DashboardView,
  monitor: MonitorView,
  processes: ProcessesView,
  files: FilesView,
  devices: DevicesView,
  security: SecurityView,
} as const;

export default function Home() {
  const [booted, setBooted] = useState(false);
  const { view } = useTekaStore();

  useEffect(() => {
    const t = setTimeout(() => setBooted(true), 2000);
    return () => clearTimeout(t);
  }, []);

  const ActiveView = VIEWS[view];

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <AnimatePresence>{!booted && <Splash key="splash" />}</AnimatePresence>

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
