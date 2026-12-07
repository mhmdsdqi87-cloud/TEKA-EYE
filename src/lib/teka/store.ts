import { create } from "zustand";

export type ViewKey =
  | "dashboard"
  | "monitor"
  | "processes"
  | "files"
  | "devices"
  | "security"
  | "about";

export const VIEW_TITLES: Record<ViewKey, string> = {
  dashboard: "Command Dashboard",
  monitor: "System Monitor",
  processes: "Process Manager",
  files: "File Manager",
  devices: "Device Management",
  security: "Security & Audit",
  about: "About TEKA EYE",
};

interface TekaState {
  view: ViewKey;
  setView: (v: ViewKey) => void;
}

export const useTekaStore = create<TekaState>((set) => ({
  view: "dashboard",
  setView: (view) => set({ view }),
}));

/** Cross-view refresh signal (e.g. after emergency disconnect). */
export function broadcastRefresh(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("teka:refresh"));
  }
}
