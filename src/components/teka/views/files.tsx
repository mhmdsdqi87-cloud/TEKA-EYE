"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import {
  Folder,
  FileText,
  File as FileIcon,
  Image as ImageIcon,
  FileArchive,
  FileVideo,
  FileAudio,
  Lock,
  Plus,
  Upload,
  Download,
  Pencil,
  Copy,
  MoveRight,
  Trash2,
  Search,
  RefreshCw,
  ChevronRight,
  FolderOpen,
  X,
} from "lucide-react";
import { apiGet, apiPost } from "@/lib/teka/api";
import { broadcastRefresh } from "@/lib/teka/store";
import { fmtBytes, fmtDateTime } from "@/lib/teka/format";
import type { FileEntry, FileSearchResult } from "@/lib/teka/types";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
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
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

function iconFor(entry: FileEntry) {
  if (entry.kind === "dir") return Folder;
  switch (entry.ext) {
    case "txt":
    case "md":
    case "json":
    case "csv":
    case "log":
      return FileText;
    case "png":
    case "jpg":
    case "jpeg":
    case "gif":
    case "webp":
    case "svg":
      return ImageIcon;
    case "zip":
    case "gz":
    case "tar":
      return FileArchive;
    case "mp4":
    case "mov":
    case "avi":
      return FileVideo;
    case "mp3":
    case "wav":
      return FileAudio;
    default:
      return FileIcon;
  }
}

interface ListResponse {
  path: string;
  root: string;
  entries: FileEntry[];
}

export function FilesView() {
  const [path, setPath] = useState("");
  const [data, setData] = useState<ListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");

  const [newFolderOpen, setNewFolderOpen] = useState(false);
  const [newFolderName, setNewFolderName] = useState("");
  const [renameTarget, setRenameTarget] = useState<FileEntry | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<FileEntry | null>(null);
  const [deleteRecursive, setDeleteRecursive] = useState(false);
  const [transferTarget, setTransferTarget] = useState<{
    entry: FileEntry;
    mode: "copy" | "move";
  } | null>(null);
  const [transferDest, setTransferDest] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<FileSearchResult[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [transfer, setTransfer] = useState<{
    kind: "upload" | "download";
    name: string;
    pct: number;
  } | null>(null);
  const uploadRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async (rel: string) => {
    setLoading(true);
    setError(null);
    try {
      const d = await apiGet<ListResponse>(
        `/api/files/list?path=${encodeURIComponent(rel)}`
      );
      setData(d);
    } catch (e) {
      setError(e instanceof Error ? e.message : "REQUEST_FAILED");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(path);
  }, [path, load]);

  const entries = (data?.entries ?? []).filter((e) =>
    filter.trim() ? e.name.toLowerCase().includes(filter.trim().toLowerCase()) : true
  );
  const segments = path ? path.split("/") : [];

  const joinPath = (base: string, name: string) =>
    base ? `${base}/${name}` : name;

  const runOp = async (body: Record<string, unknown>, successMsg: string) => {
    try {
      await apiPost("/api/files/ops", body);
      toast.success(successMsg);
      await load(path);
      broadcastRefresh();
    } catch (e) {
      toast.error("Operation refused", {
        description: e instanceof Error ? e.message : "Request failed",
      });
    }
  };

  const uploadFile = (file: File) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", file);
    form.append("path", path);
    setTransfer({ kind: "upload", name: file.name, pct: 0 });
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        setTransfer({ kind: "upload", name: file.name, pct: (e.loaded / e.total) * 100 });
      }
    };
    xhr.onload = async () => {
      if (xhr.status === 200) {
        toast.success(`Uploaded ${file.name}`);
        await load(path);
        broadcastRefresh();
      } else {
        let msg = `Upload failed (${xhr.status})`;
        try {
          const b = JSON.parse(xhr.responseText);
          if (b.message) msg = b.message;
        } catch {
          /* ignore */
        }
        toast.error(msg);
      }
      setTransfer(null);
      if (uploadRef.current) uploadRef.current.value = "";
    };
    xhr.onerror = () => {
      toast.error("Upload connection lost");
      setTransfer(null);
    };
    xhr.open("POST", "/api/files/upload");
    xhr.send(form);
  };

  const downloadEntry = async (entry: FileEntry) => {
    const rel = joinPath(path, entry.name);
    try {
      setTransfer({ kind: "download", name: entry.name, pct: 0 });
      const res = await fetch(
        `/api/files/download?path=${encodeURIComponent(rel)}`,
        { cache: "no-store" }
      );
      if (!res.ok) {
        const b = await res.json().catch(() => null);
        throw new Error(b?.message ?? `Download failed (${res.status})`);
      }
      const total = Number(res.headers.get("content-length") ?? 0);
      const reader = res.body?.getReader();
      const chunks: Uint8Array[] = [];
      let received = 0;
      if (reader) {
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          if (value) {
            chunks.push(value);
            received += value.length;
            if (total > 0) setTransfer({ kind: "download", name: entry.name, pct: (received / total) * 100 });
          }
        }
      }
      const blob = new Blob(chunks as BlobPart[]);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = entry.name;
      a.click();
      URL.revokeObjectURL(url);
      toast.success(`Downloaded ${entry.name} (${fmtBytes(blob.size)})`);
    } catch (e) {
      toast.error("Download failed", {
        description: e instanceof Error ? e.message : "Request failed",
      });
    } finally {
      setTransfer(null);
    }
  };

  const runSearch = async () => {
    setSearching(true);
    try {
      const res = await apiGet<{ results: FileSearchResult[] }>(
        `/api/files/search?q=${encodeURIComponent(searchQuery)}`
      );
      setSearchResults(res.results);
    } catch (e) {
      toast.error("Search failed", {
        description: e instanceof Error ? e.message : "Request failed",
      });
      setSearchResults([]);
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Sandbox notice + toolbar */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2 rounded-lg border border-[#C9A34A44] bg-[#C9A34A0D] px-3 py-2 text-xs text-[#E8C878]">
          <Lock className="h-3.5 w-3.5" />
          Sandboxed vault — access outside the approved root is blocked and audited
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <div className="relative w-44">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Filter names..."
              className="border-border bg-card pl-9"
              aria-label="Filter entries"
            />
          </div>
          <Button
            variant="outline"
            size="sm"
            className="h-9 border-border bg-card"
            onClick={() => {
              setSearchOpen(true);
              setSearchResults(null);
              setSearchQuery("");
            }}
          >
            <Search className="h-4 w-4" />
            Deep search
          </Button>
          <Button
            variant="outline"
            size="sm"
            className="h-9 border-border bg-card"
            onClick={() => {
              setNewFolderName("");
              setNewFolderOpen(true);
            }}
          >
            <Plus className="h-4 w-4" />
            New folder
          </Button>
          <Button
            size="sm"
            className="h-9 bg-primary font-semibold text-primary-foreground hover:bg-[#d8b45e]"
            onClick={() => uploadRef.current?.click()}
          >
            <Upload className="h-4 w-4" />
            Upload
          </Button>
          <input
            ref={uploadRef}
            type="file"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) uploadFile(f);
            }}
            aria-label="Upload file"
          />
        </div>
      </div>

      {/* Breadcrumb */}
      <div className="flex items-center gap-1 overflow-x-auto rounded-lg border border-border bg-card px-3 py-2 text-sm">
        <button
          onClick={() => setPath("")}
          className="flex items-center gap-1.5 font-semibold tracking-wide text-[#C9A34A] hover:text-[#E8C878]"
        >
          <FolderOpen className="h-4 w-4" />
          VAULT
        </button>
        {segments.map((seg, i) => (
          <span key={i} className="flex items-center gap-1">
            <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />
            <button
              onClick={() => setPath(segments.slice(0, i + 1).join("/"))}
              className={cn(
                "rounded px-1.5 py-0.5 font-mono text-xs transition-colors hover:text-[#E8C878]",
                i === segments.length - 1 ? "text-foreground" : "text-muted-foreground"
              )}
            >
              {seg}
            </button>
          </span>
        ))}
        <span className="ml-auto hidden font-mono text-[10px] text-muted-foreground/60 lg:inline">
          {data?.root ?? ""}
        </span>
      </div>

      {/* Transfer progress */}
      {transfer && (
        <div className="rounded-lg border border-[#C9A34A44] bg-[#C9A34A0D] px-4 py-3">
          <div className="flex items-center justify-between text-xs">
            <span className="text-[#E8C878]">
              {transfer.kind === "upload" ? "Uploading" : "Downloading"} {transfer.name}
            </span>
            <span className="font-mono text-[#E8C878]">{Math.round(transfer.pct)}%</span>
          </div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10">
            <div
              className="h-full bg-gradient-to-r from-[#8F7430] to-[#E8C878] transition-all"
              style={{ width: `${transfer.pct}%` }}
            />
          </div>
        </div>
      )}

      {/* Listing */}
      <div className="rounded-xl border border-border bg-card">
        {loading && !data ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-10 bg-white/5" />
            ))}
          </div>
        ) : error ? (
          <div className="flex items-center gap-3 p-6 text-sm text-[#D9534F]">
            <X className="h-4 w-4" />
            {error}
            <Button variant="outline" size="sm" onClick={() => load(path)}>
              Retry
            </Button>
          </div>
        ) : (
          <div className="max-h-[480px] overflow-y-auto">
            {entries.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-14 text-center">
                <FolderOpen className="h-8 w-8 text-muted-foreground/40" />
                <p className="mt-3 text-sm text-muted-foreground">
                  {filter
                    ? `No entries match "${filter}" in this folder.`
                    : "This folder is empty."}
                </p>
              </div>
            ) : (
              entries.map((entry) => {
                const Icon = iconFor(entry);
                const rel = joinPath(path, entry.name);
                return (
                  <div
                    key={entry.name}
                    className="group flex items-center gap-3 border-b border-border/60 px-4 py-2.5 transition-colors last:border-0 hover:bg-white/[0.02]"
                  >
                    <button
                      className="flex min-w-0 flex-1 items-center gap-3 text-left"
                      onClick={() => entry.kind === "dir" && setPath(rel)}
                      aria-label={entry.kind === "dir" ? `Open ${entry.name}` : entry.name}
                    >
                      <Icon
                        className={cn(
                          "h-4.5 w-4.5 shrink-0",
                          entry.kind === "dir" ? "text-[#C9A34A]" : "text-muted-foreground"
                        )}
                      />
                      <span className="min-w-0 flex-1">
                        <span
                          className={cn(
                            "block truncate text-sm",
                            entry.kind === "dir"
                              ? "font-medium text-foreground group-hover:text-[#E8C878]"
                              : "text-foreground/90"
                          )}
                        >
                          {entry.name}
                        </span>
                        <span className="block text-[11px] text-muted-foreground/70">
                          {entry.kind === "dir"
                            ? "Folder"
                            : `${fmtBytes(entry.size)} — ${fmtDateTime(entry.mtime)}`}
                        </span>
                      </span>
                      {entry.kind === "dir" && (
                        <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground/50" />
                      )}
                    </button>
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-8 w-8 p-0 text-muted-foreground"
                          aria-label={`Actions for ${entry.name}`}
                        >
                          <span className="sr-only">Actions</span>
                          <span className="text-lg leading-none">...</span>
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end" className="border-border bg-popover">
                        {entry.kind === "file" && (
                          <DropdownMenuItem onClick={() => downloadEntry(entry)}>
                            <Download className="mr-2 h-4 w-4" /> Download
                          </DropdownMenuItem>
                        )}
                        <DropdownMenuItem
                          onClick={() => {
                            setRenameTarget(entry);
                            setRenameValue(entry.name);
                          }}
                        >
                          <Pencil className="mr-2 h-4 w-4" /> Rename
                        </DropdownMenuItem>
                        <DropdownMenuItem
                          onClick={() => {
                            setTransferTarget({ entry, mode: "copy" });
                            setTransferDest(path);
                          }}
                        >
                          <Copy className="mr-2 h-4 w-4" /> Copy to...
                        </DropdownMenuItem>
                        <DropdownMenuItem
                          onClick={() => {
                            setTransferTarget({ entry, mode: "move" });
                            setTransferDest(path);
                          }}
                        >
                          <MoveRight className="mr-2 h-4 w-4" /> Move to...
                        </DropdownMenuItem>
                        <DropdownMenuSeparator className="bg-border" />
                        <DropdownMenuItem
                          onClick={() => {
                            setDeleteTarget(entry);
                            setDeleteRecursive(false);
                          }}
                          className="text-[#D9534F] focus:text-[#D9534F]"
                        >
                          <Trash2 className="mr-2 h-4 w-4" /> Delete
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </div>
                );
              })
            )}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between text-[11px] text-muted-foreground">
        <span>
          {entries.length} entr{entries.length === 1 ? "y" : "ies"}
          {filter && ` matching "${filter}"`}
        </span>
        <Badge variant="outline" className="border-border font-mono text-muted-foreground">
          /{path}
        </Badge>
      </div>

      {/* New folder */}
      <Dialog open={newFolderOpen} onOpenChange={setNewFolderOpen}>
        <DialogContent className="border-border bg-popover">
          <DialogHeader>
            <DialogTitle>New folder</DialogTitle>
            <DialogDescription>
              Created inside <span className="font-mono text-foreground">/{path}</span>
            </DialogDescription>
          </DialogHeader>
          <Input
            value={newFolderName}
            onChange={(e) => setNewFolderName(e.target.value)}
            placeholder="Folder name"
            aria-label="Folder name"
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setNewFolderOpen(false)}>
              Cancel
            </Button>
            <Button
              className="bg-primary text-primary-foreground hover:bg-[#d8b45e]"
              disabled={!newFolderName.trim()}
              onClick={async () => {
                await runOp(
                  { action: "mkdir", path: joinPath(path, newFolderName.trim()) },
                  `Folder "${newFolderName.trim()}" created`
                );
                setNewFolderOpen(false);
              }}
            >
              Create
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Rename */}
      <Dialog
        open={!!renameTarget}
        onOpenChange={(o) => !o && setRenameTarget(null)}
      >
        <DialogContent className="border-border bg-popover">
          <DialogHeader>
            <DialogTitle>Rename</DialogTitle>
            <DialogDescription>
              Enter a new name — the entry stays inside{" "}
              <span className="font-mono text-foreground">/{path}</span>
            </DialogDescription>
          </DialogHeader>
          <Input
            value={renameValue}
            onChange={(e) => setRenameValue(e.target.value)}
            aria-label="New name"
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setRenameTarget(null)}>
              Cancel
            </Button>
            <Button
              className="bg-primary text-primary-foreground hover:bg-[#d8b45e]"
              disabled={!renameValue.trim()}
              onClick={async () => {
                if (!renameTarget) return;
                await runOp(
                  { action: "rename", path: joinPath(path, renameTarget.name), name: renameValue.trim() },
                  `Renamed to "${renameValue.trim()}"`
                );
                setRenameTarget(null);
              }}
            >
              Rename
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Copy / move */}
      <Dialog
        open={!!transferTarget}
        onOpenChange={(o) => !o && setTransferTarget(null)}
      >
        <DialogContent className="border-border bg-popover">
          <DialogHeader>
            <DialogTitle>
              {transferTarget?.mode === "copy" ? "Copy" : "Move"}{" "}
              <span className="font-mono text-[#E8C878]">
                {transferTarget?.entry.name}
              </span>
            </DialogTitle>
            <DialogDescription>
              Destination folder inside the vault, e.g. <span className="font-mono">Backups</span> or{" "}
              <span className="font-mono">Projects/teka-eye</span>
            </DialogDescription>
          </DialogHeader>
          <Input
            value={transferDest}
            onChange={(e) => setTransferDest(e.target.value)}
            placeholder="Destination folder"
            aria-label="Destination folder"
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setTransferTarget(null)}>
              Cancel
            </Button>
            <Button
              className="bg-primary text-primary-foreground hover:bg-[#d8b45e]"
              onClick={async () => {
                if (!transferTarget) return;
                const base = transferTarget.entry.name;
                await runOp(
                  {
                    action: transferTarget.mode,
                    path: joinPath(path, base),
                    destination: transferDest.trim()
                      ? `${transferDest.trim()}/${base}`
                      : base,
                  },
                  `${transferTarget.mode === "copy" ? "Copied" : "Moved"} "${base}"`
                );
                setTransferTarget(null);
              }}
            >
              {transferTarget?.mode === "copy" ? "Copy here" : "Move here"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Delete */}
      <AlertDialog
        open={!!deleteTarget}
        onOpenChange={(o) => !o && setDeleteTarget(null)}
      >
        <AlertDialogContent className="border-border bg-popover">
          <AlertDialogHeader>
            <AlertDialogTitle>Delete {deleteTarget?.kind === "dir" ? "folder" : "file"}?</AlertDialogTitle>
            <AlertDialogDescription>
              <span className="font-mono text-foreground">{deleteTarget?.name}</span> will
              be permanently removed from the vault. This action is recorded in the audit
              log.
              {deleteTarget?.kind === "dir" && (
                <label className="mt-3 flex items-center gap-2 text-xs text-foreground">
                  <input
                    type="checkbox"
                    checked={deleteRecursive}
                    onChange={(e) => setDeleteRecursive(e.target.checked)}
                    className="h-3.5 w-3.5 accent-[#C9A34A]"
                  />
                  Include folder contents (recursive)
                </label>
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              className="bg-[#D9534F] text-white hover:bg-[#c2453f]"
              onClick={async () => {
                if (!deleteTarget) return;
                await runOp(
                  {
                    action: "delete",
                    path: joinPath(path, deleteTarget.name),
                    recursive: deleteRecursive,
                  },
                  `Deleted "${deleteTarget.name}"`
                );
                setDeleteTarget(null);
              }}
            >
              Delete permanently
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Deep search */}
      <Dialog open={searchOpen} onOpenChange={setSearchOpen}>
        <DialogContent className="border-border bg-popover">
          <DialogHeader>
            <DialogTitle>Deep search the vault</DialogTitle>
            <DialogDescription>
              Filename search up to 3 levels deep across the entire approved vault.
            </DialogDescription>
          </DialogHeader>
          <div className="flex gap-2">
            <Input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="e.g. report, snapshot, notes"
              aria-label="Search query"
              onKeyDown={(e) => e.key === "Enter" && runSearch()}
            />
            <Button
              className="bg-primary text-primary-foreground hover:bg-[#d8b45e]"
              onClick={runSearch}
              disabled={!searchQuery.trim() || searching}
            >
              {searching ? "..." : "Search"}
            </Button>
          </div>
          <div className="max-h-64 space-y-1 overflow-y-auto">
            {searchResults?.map((r) => (
              <button
                key={r.path}
                className="flex w-full items-center gap-2 rounded-lg border border-border bg-white/[0.02] px-3 py-2 text-left text-xs transition-colors hover:border-[#C9A34A55]"
                onClick={() => {
                  setPath(r.path.split("/").slice(0, -1).join("/"));
                  setSearchOpen(false);
                }}
              >
                {r.kind === "dir" ? (
                  <Folder className="h-3.5 w-3.5 text-[#C9A34A]" />
                ) : (
                  <FileIcon className="h-3.5 w-3.5 text-muted-foreground" />
                )}
                <span className="truncate text-foreground">{r.name}</span>
                <span className="ml-auto truncate font-mono text-[10px] text-muted-foreground">
                  /{r.path}
                </span>
              </button>
            ))}
            {searchResults && searchResults.length === 0 && (
              <p className="py-4 text-center text-xs text-muted-foreground">
                No matches found in the vault.
              </p>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
