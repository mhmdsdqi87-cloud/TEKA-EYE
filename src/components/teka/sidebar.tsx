"use client";

import {
  LayoutDashboard,
  Activity,
  ListTree,
  FolderOpen,
  Smartphone,
  ShieldCheck,
  Radio,
  Info,
} from "lucide-react";
import { TekaEyeLogo, TekaWordmark } from "./logo";
import { useTekaStore, type ViewKey } from "@/lib/teka/store";
import { cn } from "@/lib/utils";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Menu } from "lucide-react";
import { useState } from "react";

const NAV: { key: ViewKey; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { key: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { key: "monitor", label: "System Monitor", icon: Activity },
  { key: "processes", label: "Processes", icon: ListTree },
  { key: "files", label: "File Manager", icon: FolderOpen },
  { key: "devices", label: "Devices", icon: Smartphone },
  { key: "security", label: "Security & Audit", icon: ShieldCheck },
  { key: "about", label: "About", icon: Info },
];

function NavList({ onNavigate }: { onNavigate?: () => void }) {
  const { view, setView } = useTekaStore();
  return (
    <nav aria-label="Main navigation" className="flex flex-col gap-1 px-3">
      {NAV.map(({ key, label, icon: Icon }) => {
        const active = view === key;
        return (
          <button
            key={key}
            onClick={() => {
              setView(key);
              onNavigate?.();
            }}
            aria-current={active ? "page" : undefined}
            className={cn(
              "group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors",
              active
                ? "bg-white/[0.04] text-[#E8C878]"
                : "text-muted-foreground hover:bg-white/[0.03] hover:text-foreground"
            )}
          >
            {active && (
              <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-full bg-[#C9A34A]" />
            )}
            <Icon
              className={cn(
                "h-[18px] w-[18px]",
                active ? "text-[#C9A34A]" : "text-muted-foreground group-hover:text-foreground"
              )}
            />
            <span className="font-medium tracking-wide">{label}</span>
          </button>
        );
      })}
    </nav>
  );
}

function BrandBlock() {
  return (
    <div className="flex items-center gap-3 px-5 pb-5 pt-6">
      <TekaEyeLogo size={38} />
      <TekaWordmark />
    </div>
  );
}

function SidebarFooterInfo() {
  return (
    <div className="mt-auto space-y-2 px-5 pb-6 pt-4">
      <div className="flex items-center gap-2 text-[10px] font-medium uppercase tracking-[0.18em] text-muted-foreground">
        <Radio className="h-3 w-3 text-[#C9A34A]" />
        Local network mode
      </div>
      <div className="font-mono text-[10px] text-muted-foreground/60">
        v1.0.0 — offline-first edition
      </div>
    </div>
  );
}

/** Desktop rail. */
export function Sidebar() {
  return (
    <aside className="hidden w-[248px] shrink-0 flex-col border-r border-sidebar-border bg-sidebar lg:flex">
      <BrandBlock />
      <div className="h-px bg-white/5" />
      <div className="pt-4">
        <NavList />
      </div>
      <SidebarFooterInfo />
    </aside>
  );
}

/** Mobile slide-over navigation. */
export function MobileNav() {
  const [open, setOpen] = useState(false);
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger
        aria-label="Open navigation"
        className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-border text-muted-foreground transition-colors hover:text-foreground lg:hidden"
      >
        <Menu className="h-5 w-5" />
      </SheetTrigger>
      <SheetContent
        side="left"
        className="w-[280px] border-border bg-[#0C0C0C] p-0"
      >
        <SheetHeader className="sr-only">
          <SheetTitle>TEKA EYE navigation</SheetTitle>
        </SheetHeader>
        <div className="flex h-full flex-col">
          <BrandBlock />
          <div className="h-px bg-white/5" />
          <div className="pt-4">
            <NavList onNavigate={() => setOpen(false)} />
          </div>
          <SidebarFooterInfo />
        </div>
      </SheetContent>
    </Sheet>
  );
}
