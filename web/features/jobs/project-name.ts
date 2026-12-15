"use client";

import { useCallback, useSyncExternalStore } from "react";
import type { Job } from "@/lib/api-types";

/** "podcast_ep42.mp4" -> "Podcast ep42". Falls back to the job id. */
export function defaultName(job: Job): string {
  const raw = String(job.input?.name ?? "").trim();
  if (!raw) return job.id;
  const base = raw.replace(/\.[a-z0-9]{2,5}$/i, "").replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim() || raw;
  return base[0].toUpperCase() + base.slice(1);
}

// Renames live in this browser only (the API has no rename yet).
const KEY = "kairos-project-names";
const EVENT = "kairos-project-names";
const EMPTY = "{}";

function read(): string {
  try {
    return localStorage.getItem(KEY) ?? EMPTY;
  } catch {
    return EMPTY;
  }
}

function subscribe(fn: () => void) {
  window.addEventListener(EVENT, fn);
  window.addEventListener("storage", fn);
  return () => {
    window.removeEventListener(EVENT, fn);
    window.removeEventListener("storage", fn);
  };
}

/** Project names with this browser's renames applied, and a setter. An empty name resets to the default. */
export function useProjectNames() {
  const raw = useSyncExternalStore(subscribe, read, () => EMPTY);
  const names = JSON.parse(raw) as Record<string, string>;
  const nameOf = (job: Job) => names[job.id] || defaultName(job);
  const rename = useCallback((id: string, name: string) => {
    const next = JSON.parse(read()) as Record<string, string>;
    if (name.trim()) next[id] = name.trim();
    else delete next[id];
    localStorage.setItem(KEY, JSON.stringify(next));
    window.dispatchEvent(new Event(EVENT));
  }, []);
  return { nameOf, rename };
}
