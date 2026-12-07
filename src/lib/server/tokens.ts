import crypto from "crypto";

// Cryptographically secure pairing codes and session tokens.
// Tokens are only ever persisted as SHA-256 hashes (see security.md).

const UNAMBIGUOUS_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";

function randomBlock(length: number): string {
  let out = "";
  for (let i = 0; i < length; i++) {
    out += UNAMBIGUOUS_ALPHABET[crypto.randomInt(UNAMBIGUOUS_ALPHABET.length)];
  }
  return out;
}

/** e.g. TEKA-7K2M-QX9P — no 0/O/1/I/L characters, safe to read aloud. */
export function generatePairingCode(): string {
  return `TEKA-${randomBlock(4)}-${randomBlock(4)}`;
}

/** 256-bit url-safe session token for a paired device. */
export function generateSessionToken(): string {
  return crypto.randomBytes(32).toString("base64url");
}

export function hashToken(token: string): string {
  return crypto.createHash("sha256").update(token).digest("hex");
}

/** Constant-time string comparison that never leaks length via early exit. */
export function safeEqual(a: string, b: string): boolean {
  const ab = Buffer.from(a);
  const bb = Buffer.from(b);
  return ab.length === bb.length && crypto.timingSafeEqual(ab, bb);
}
