"use client";

import { useEffect, useRef, useState } from "react";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    cache: "no-store",
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let message = `REQUEST_FAILED (${res.status})`;
    try {
      const body = await res.json();
      if (body?.message) message = body.message;
      else if (body?.error) message = body.error;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message);
  }
  return (await res.json()) as T;
}

export function apiGet<T>(url: string): Promise<T> {
  return request<T>(url);
}

export function apiPost<T>(url: string, body?: unknown): Promise<T> {
  return request<T>(url, { method: "POST", body: JSON.stringify(body ?? {}) });
}

export function apiPatch<T>(url: string, body: unknown): Promise<T> {
  return request<T>(url, { method: "PATCH", body: JSON.stringify(body) });
}

/**
 * Polling hook with graceful error surface and a manual refresh trigger
 * (listens for the global "teka:refresh" event). `onData` runs for every
 * successful fetch — safe for accumulating history outside effect bodies.
 */
export function usePolling<T>(
  url: string,
  intervalMs: number,
  onData?: (data: T) => void
) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const urlRef = useRef(url);
  urlRef.current = url;
  const cbRef = useRef(onData);
  cbRef.current = onData;

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const run = async () => {
      try {
        const d = await apiGet<T>(urlRef.current);
        if (!alive) return;
        setData(d);
        setError(null);
        cbRef.current?.(d);
      } catch (e) {
        if (!alive) return;
        setError(e instanceof Error ? e.message : "REQUEST_FAILED");
      } finally {
        if (alive) {
          setLoading(false);
          timer = setTimeout(run, intervalMs);
        }
      }
    };

    run();
    const onRefresh = () => {
      if (timer) clearTimeout(timer);
      run();
    };
    window.addEventListener("teka:refresh", onRefresh);
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
      window.removeEventListener("teka:refresh", onRefresh);
    };
  }, [intervalMs]);

  return { data, error, loading };
}
