"use client";

import { useState } from "react";
import { Eye, EyeOff, Loader2, Lock, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

// Operator console gate: first-run PIN setup or login. The Control
// Center is a privileged surface, so nothing renders until the
// operator session is established (HttpOnly cookie, server-verified).

interface OperatorGateProps {
  mode: "setup" | "login";
  onSuccess: () => void;
}

export function OperatorGate({ mode, onSuccess }: OperatorGateProps) {
  const [pin, setPin] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showPin, setShowPin] = useState(false);

  const submit = async () => {
    setError(null);
    if (mode === "setup" && pin !== confirm) {
      setError("PINs do not match");
      return;
    }
    setBusy(true);
    try {
      const res = await fetch("/api/operator/setup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin }),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        setError(body?.message ?? `Authentication failed (${res.status})`);
        return;
      }
      onSuccess();
    } catch {
      setError("Network error — is the Control Center running?");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#080808] px-4">
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.35]"
        style={{
          backgroundImage:
            "radial-gradient(circle at 50% 40%, rgba(201,163,74,0.08), transparent 55%)",
        }}
      />
      <div className="relative w-full max-w-sm rounded-xl border border-[#2a2a2a] bg-[#0d0d0d]/90 p-6 shadow-[0_0_60px_rgba(201,163,74,0.08)]">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-md border border-[#C9A34A]/40 bg-[#C9A34A]/10">
            <ShieldCheck className="h-5 w-5 text-[#C9A34A]" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-[0.2em] text-[#E8D9B0]">
              TEKA EYE
            </h1>
            <p className="text-xs text-zinc-500">
              {mode === "setup"
                ? "FIRST RUN — SET OPERATOR PIN"
                : "OPERATOR AUTHENTICATION REQUIRED"}
            </p>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!busy) void submit();
          }}
          className="space-y-4"
        >
          <div className="space-y-2">
            <Label htmlFor="operator-pin" className="text-xs text-zinc-400">
              {mode === "setup" ? "Choose operator PIN (min 6 chars)" : "Operator PIN"}
            </Label>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-600" aria-hidden="true" />
              <Input
                id="operator-pin"
                type={showPin ? "text" : "password"}
                inputMode="numeric"
                autoComplete={mode === "setup" ? "new-password" : "current-password"}
                value={pin}
                onChange={(e) => setPin(e.target.value)}
                className="border-[#2a2a2a] bg-[#111] pl-9 pr-10 font-mono tracking-widest text-zinc-100"
                placeholder="••••••"
                autoFocus
              />
              <button
                type="button"
                onClick={() => setShowPin((v) => !v)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-600 hover:text-zinc-300"
                aria-label={showPin ? "Hide PIN" : "Show PIN"}
              >
                {showPin ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          {mode === "setup" && (
            <div className="space-y-2">
              <Label htmlFor="operator-pin-confirm" className="text-xs text-zinc-400">
                Confirm PIN
              </Label>
              <Input
                id="operator-pin-confirm"
                type={showPin ? "text" : "password"}
                inputMode="numeric"
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                className="border-[#2a2a2a] bg-[#111] font-mono tracking-widest text-zinc-100"
                placeholder="••••••"
              />
            </div>
          )}

          {error && (
            <p className="rounded-md border border-red-900/50 bg-red-950/40 px-3 py-2 text-xs text-red-300">
              {error}
            </p>
          )}

          <Button
            type="submit"
            disabled={busy || pin.length < 6}
            className="w-full bg-[#C9A34A] font-semibold tracking-wide text-black hover:bg-[#d8b45a]"
          >
            {busy ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : mode === "setup" ? (
              "CREATE OPERATOR PIN"
            ) : (
              "UNLOCK CONSOLE"
            )}
          </Button>
        </form>

        <p className="mt-4 text-center text-[11px] leading-relaxed text-zinc-600">
          The PIN is stored only as a scrypt hash on this machine.
          Sessions expire after 8 hours.
        </p>
      </div>
    </div>
  );
}
