"use client";

import { useEffect, useState } from "react";

type Pending = { resolve: (v: unknown) => void; reject: (e: unknown) => void; progress?: (p: unknown) => void };

let worker: Worker | null = null;
let seq = 0;
const pending = new Map<number, Pending>();
let readyPromise: Promise<void> | null = null;

function start(): Promise<void> {
  if (readyPromise) return readyPromise;
  readyPromise = new Promise((resolve, reject) => {
    worker = new Worker("/engine/worker.mjs", { type: "module" });
    worker.onmessage = ({ data }) => {
      if (data.type === "ready") return resolve();
      if (data.type === "fatal") return reject(new Error(data.error));
      const p = pending.get(data.id);
      if (!p) return;
      if (data.progress) return p.progress?.(data.progress);
      pending.delete(data.id);
      if (data.ok) p.resolve(data.result);
      else p.reject(new Error(data.error));
    };
    worker.onerror = (e) => reject(new Error(e.message || "Engine failed to start"));
  });
  return readyPromise;
}

/** Warm the engine early (e.g. on the landing page) so the calculator opens instantly. */
export function preloadEngine() {
  if (typeof window !== "undefined") start().catch(() => {});
}

export type EngineFn = "catalog" | "assess" | "room_catalog" | "room_assess" | "field_run";

export async function call<T>(fn: EngineFn, arg?: unknown, progress?: (p: unknown) => void): Promise<T> {
  await start();
  const id = ++seq;
  return new Promise<T>((resolve, reject) => {
    pending.set(id, { resolve: resolve as (v: unknown) => void, reject, progress });
    worker!.postMessage({ id, fn, arg: arg === undefined ? undefined : JSON.stringify(arg) });
  });
}

export function useEngineStatus() {
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<string>();
  useEffect(() => {
    start().then(
      () => setStatus("ready"),
      (e) => {
        setStatus("error");
        setError(String(e));
      },
    );
  }, []);
  return { status, error };
}
