import { promises as fs } from "fs";
import path from "path";

// Sandboxed file vault. Access is restricted to explicitly approved roots —
// sensitive system directories are never exposed, and path traversal is
// rejected at every entry point.

export const VAULT_ROOT =
  process.env.TEKA_VAULT_ROOT || "/home/z/my-project/teka-vault";

export class VaultError extends Error {
  code: "PATH_FORBIDDEN" | "NOT_FOUND" | "INVALID_TARGET" | "CONFLICT";
  constructor(code: VaultError["code"], message: string) {
    super(message);
    this.code = code;
  }
}

export interface FileEntry {
  name: string;
  kind: "dir" | "file";
  size: number;
  mtime: string;
  ext: string;
}

/** Resolve a vault-relative path, rejecting traversal outside the root. */
export function resolveSafe(rel: string): string {
  const clean = (rel ?? "").replace(/\0/g, "");
  if (clean.includes("..")) {
    throw new VaultError("PATH_FORBIDDEN", "Path traversal is not allowed");
  }
  const abs = path.resolve(VAULT_ROOT, clean);
  if (abs !== VAULT_ROOT && !abs.startsWith(VAULT_ROOT + path.sep)) {
    throw new VaultError("PATH_FORBIDDEN", "Target is outside the approved vault");
  }
  return abs;
}

function toEntry(
  name: string,
  kind: "dir" | "file",
  stat: { size: number; mtimeMs: number }
): FileEntry {
  return {
    name,
    kind,
    size: stat.size,
    mtime: new Date(stat.mtimeMs).toISOString(),
    ext: kind === "file" ? path.extname(name).replace(".", "").toLowerCase() : "",
  };
}

export async function listDir(rel: string): Promise<FileEntry[]> {
  const abs = resolveSafe(rel);
  let dirents;
  try {
    dirents = await fs.readdir(abs, { withFileTypes: true });
  } catch {
    throw new VaultError("NOT_FOUND", `Directory not found: /${rel}`);
  }
  const entries: FileEntry[] = [];
  for (const d of dirents) {
    try {
      const st = await fs.stat(path.join(abs, d.name));
      entries.push(toEntry(d.name, d.isDirectory() ? "dir" : "file", st));
    } catch {
      /* entry vanished between readdir and stat */
    }
  }
  return entries.sort((a, b) => {
    if (a.kind !== b.kind) return a.kind === "dir" ? -1 : 1;
    return a.name.localeCompare(b.name);
  });
}

export async function mkdir(rel: string): Promise<void> {
  const abs = resolveSafe(rel);
  if (abs === VAULT_ROOT) throw new VaultError("INVALID_TARGET", "Vault root already exists");
  await fs
    .mkdir(abs, { recursive: true })
    .catch((e: NodeJS.ErrnoException) => {
      if (e.code === "EEXIST")
        throw new VaultError("CONFLICT", "A folder with that name already exists");
      throw new VaultError("INVALID_TARGET", "Cannot create folder here");
    });
}

async function assertNotRoot(rel: string): Promise<string> {
  const abs = resolveSafe(rel);
  if (abs === VAULT_ROOT)
    throw new VaultError("INVALID_TARGET", "The vault root cannot be modified");
  return abs;
}

export async function rename(from: string, toName: string): Promise<void> {
  const src = await assertNotRoot(from);
  if (
    !toName ||
    toName.includes("/") ||
    toName.includes("\\") ||
    toName.includes("..")
  ) {
    throw new VaultError("INVALID_TARGET", "Invalid target name");
  }
  const dst = path.join(path.dirname(src), toName);
  if (!dst.startsWith(VAULT_ROOT + path.sep)) {
    throw new VaultError("PATH_FORBIDDEN", "Target is outside the approved vault");
  }
  await fs.rename(src, dst).catch((e: NodeJS.ErrnoException) => {
    if (e.code === "EEXIST" || e.code === "ENOTEMPTY")
      throw new VaultError("CONFLICT", "Target name already exists");
    throw new VaultError("NOT_FOUND", "Source not found");
  });
}

export async function remove(rel: string, recursive: boolean): Promise<void> {
  const abs = await assertNotRoot(rel);
  const st = await fs.stat(abs).catch(() => null);
  if (!st) throw new VaultError("NOT_FOUND", "Target not found");
  if (st.isDirectory() && !recursive) {
    const inner = await fs.readdir(abs);
    if (inner.length)
      throw new VaultError("CONFLICT", "Folder is not empty");
  }
  await fs.rm(abs, { recursive: st.isDirectory(), force: false });
}

export async function copy(from: string, to: string): Promise<void> {
  const src = await assertNotRoot(from);
  const dst = resolveSafe(to);
  const st = await fs.stat(src).catch(() => null);
  if (!st) throw new VaultError("NOT_FOUND", "Source not found");
  if (st.isDirectory()) {
    await fs
      .cp(src, dst, { recursive: true, force: false })
      .catch((e: NodeJS.ErrnoException) => {
        if (e.code === "EEXIST" || e.code === "ENOTEMPTY")
          throw new VaultError("CONFLICT", "Target already exists");
        throw e;
      });
  } else {
    await fs.copyFile(src, dst).catch((e: NodeJS.ErrnoException) => {
      if (e.code === "EEXIST") throw new VaultError("CONFLICT", "Target already exists");
      throw e;
    });
  }
}

export async function move(from: string, to: string): Promise<void> {
  const src = await assertNotRoot(from);
  const dst = resolveSafe(to);
  const st = await fs.stat(src).catch(() => null);
  if (!st) throw new VaultError("NOT_FOUND", "Source not found");
  const targetDir = st.isDirectory() ? dst : path.dirname(dst);
  if (!targetDir.startsWith(VAULT_ROOT + path.sep) && targetDir !== VAULT_ROOT) {
    throw new VaultError("PATH_FORBIDDEN", "Target is outside the approved vault");
  }
  await fs.rename(src, dst).catch((e: NodeJS.ErrnoException) => {
    if (e.code === "EEXIST" || e.code === "ENOTEMPTY")
      throw new VaultError("CONFLICT", "Target already exists");
    if (e.code === "EXDEV")
      throw new VaultError("INVALID_TARGET", "Cross-device move not supported");
    throw e;
  });
}

export async function search(
  query: string,
  maxDepth = 3,
  maxResults = 200
): Promise<{ name: string; path: string; kind: "dir" | "file" }[]> {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  const results: { name: string; path: string; kind: "dir" | "file" }[] = [];
  const walk = async (rel: string, depth: number): Promise<void> => {
    if (depth > maxDepth || results.length >= maxResults) return;
    let dirents;
    try {
      dirents = await fs.readdir(resolveSafe(rel), { withFileTypes: true });
    } catch {
      return;
    }
    for (const d of dirents) {
      if (results.length >= maxResults) return;
      const childRel = rel ? `${rel}/${d.name}` : d.name;
      if (d.name.toLowerCase().includes(q)) {
        results.push({
          name: d.name,
          path: childRel,
          kind: d.isDirectory() ? "dir" : "file",
        });
      }
      if (d.isDirectory()) await walk(childRel, depth + 1);
    }
  };
  await walk("", 0);
  return results;
}

let seeded = false;

/** Creates the vault and seeds a small document set the first time only. */
export async function ensureVault(): Promise<void> {
  if (seeded) return;
  seeded = true;
  try {
    await fs.access(VAULT_ROOT);
    return;
  } catch {
    /* root missing — seed below */
  }
  const dirs = ["Documents", "Media", "Backups", "Projects/teka-eye"];
  for (const d of dirs) {
    await fs.mkdir(path.join(VAULT_ROOT, d), { recursive: true });
  }
  const stamp = new Date().toISOString();
  await fs.writeFile(
    path.join(VAULT_ROOT, "system-report.txt"),
    `TEKA EYE — vault initialized ${stamp}\nThis vault is the approved file-transfer area.\nAccess outside this directory is blocked by the path sandbox.\n`
  );
  await fs.writeFile(
    path.join(VAULT_ROOT, "Documents", "field-notes.txt"),
    "Field notes\n===========\n- Host pairing uses one-time TEKA-XXXX-XXXX codes.\n- Devices stay unapproved until the host owner accepts them.\n- Sessions are always visible on the host dashboard.\n"
  );
  await fs.writeFile(
    path.join(VAULT_ROOT, "Documents", "network-map.txt"),
    "Local network map\n=================\nRouter: local Wi-Fi (no internet required)\nHost: this machine, control center on port 3000\nClients: paired phones, tablets and PCs on the same LAN\n"
  );
  await fs.writeFile(
    path.join(VAULT_ROOT, "Projects", "teka-eye", "README.txt"),
    "TEKA EYE project workspace.\nFiles placed here can be transferred to paired devices.\n"
  );
  await fs.writeFile(
    path.join(VAULT_ROOT, "Backups", "registry-snapshot.json"),
    JSON.stringify(
      {
        exportedAt: stamp,
        devices: [],
        note: "Empty registry snapshot taken at first boot",
      },
      null,
      2
    )
  );
}
