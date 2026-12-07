/**
 * Vault sandbox security tests (bun test, no database required).
 *
 * Run: bun test tests/node/
 * These exercise the REAL containment logic against real temp fixtures:
 * traversal, symlink escapes, reserved names, and normal operations.
 */
import { afterEach, beforeAll, describe, expect, test } from "bun:test";
import fsSync from "fs";
import { promises as fs } from "fs";
import path from "path";
import os from "os";

let fixtureRoot = "";
let vault: typeof import("../../src/lib/server/vault");

beforeAll(async () => {
  fixtureRoot = fsSync.mkdtempSync(path.join(os.tmpdir(), "teka-vault-test-"));
  process.env.TEKA_VAULT_ROOT = fixtureRoot;
  // Import AFTER the env override so the module pins the fixture root.
  vault = await import("../../src/lib/server/vault");
  await fs.mkdir(path.join(fixtureRoot, "Documents"), { recursive: true });
  await fs.writeFile(path.join(fixtureRoot, "Documents", "plain.txt"), "hello teka");
  // A symlink planted inside the vault pointing OUTSIDE the vault —
  // the classic container-escape primitive.
  await fs.symlink("/etc/passwd", path.join(fixtureRoot, "Documents", "evil-link"));
});

afterEach(() => {
  /* fixtures persist per-run; tmp cleanup is OS-level */
});

describe("resolveSafe containment", () => {
  test("normal vault paths resolve inside the root", async () => {
    const real = await vault.resolveSafe("Documents/plain.txt");
    expect(real.endsWith("plain.txt")).toBe(true);
    expect(real.startsWith(await fs.realpath(fixtureRoot))).toBe(true);
  });

  test("parent traversal is rejected", async () => {
    expect(vault.resolveSafe("../outside")).rejects.toMatchObject({ code: "PATH_FORBIDDEN" });
    expect(vault.resolveSafe("Documents/../../etc")).rejects.toMatchObject({ code: "PATH_FORBIDDEN" });
  });

  test("encoded traversal segments are rejected", async () => {
    expect(vault.resolveSafe("..%2fescape")).rejects.toMatchObject({ code: "PATH_FORBIDDEN" });
  });

  test("symlink pointing outside the vault is rejected", async () => {
    await expect(vault.resolveSafe("Documents/evil-link")).rejects.toMatchObject({
      code: "PATH_FORBIDDEN",
    });
  });

  test("legitimate names containing dots are allowed", async () => {
    // regression guard: containment must not ban 'a..b.txt' style names
    await fs.writeFile(path.join(fixtureRoot, "Documents", "a..b.txt"), "ok");
    const real = await vault.resolveSafe("Documents/a..b.txt");
    expect(real.endsWith("a..b.txt")).toBe(true);
  });
});

describe("leaf-name validation", () => {
  test("Windows reserved device names are rejected", () => {
    expect(() => vault.assertSafeLeafName("CON")).toThrow();
    expect(() => vault.assertSafeLeafName("nul.txt")).toThrow();
    expect(() => vault.assertSafeLeafName("COM1")).toThrow();
  });

  test("control characters, quotes and trailing dots are rejected", () => {
    expect(() => vault.assertSafeLeafName('bad"quote')).toThrow();
    expect(() => vault.assertSafeLeafName("bad name.")).toThrow();
    expect(() => vault.assertSafeLeafName("bad name ")).toThrow();
  });

  test("normal names pass", () => {
    expect(() => vault.assertSafeLeafName("report-2026.txt")).not.toThrow();
    expect(() => vault.assertSafeLeafName("میانبر")).not.toThrow();
  });
});

describe("listDir", () => {
  test("lists seeded vault content", async () => {
    const entries = await vault.listDir("Documents");
    const names = entries.map((e) => e.name);
    expect(names).toContain("plain.txt");
    expect(names).toContain("evil-link");
    expect(names).toContain("a..b.txt");
  });

  test("missing directories map to NOT_FOUND", async () => {
    expect(vault.listDir("Documents/does-not-exist")).rejects.toMatchObject({
      code: "NOT_FOUND",
    });
  });
});
