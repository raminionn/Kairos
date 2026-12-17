// API bridge: with KAIROS_API_URL set, video jobs run on Adina's FastAPI app (api/) instead of the mock.
// The UI keeps talking to /api/mock; these routes forward video jobs to the API and map its answers.
// api/ takes a local file path and keeps clips.json on disk, so it must run on this machine, from this repo.
import { existsSync, readFileSync, statSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import { extname, join, resolve } from "node:path";
import { randomUUID } from "node:crypto";
import type { Job, Output } from "@/lib/api-types";
import { createJob } from "@/mock/store";
import { understandingMeta } from "./local";
import { apiClipOutputs, apiState, type ApiResults, type ApiSnapshot } from "./api-map";

export const API_URL = process.env.KAIROS_API_URL?.replace(/\/+$/, "") || null;
const REPO = resolve(process.cwd(), "..");
/** Where api/ writes job folders (api/app.py: REPO_ROOT / "jobs"). */
const API_JOBS = process.env.KAIROS_API_JOBS ?? join(REPO, "jobs");

interface Bridged { apiId: string; uploadDir: string; source: string; snap?: ApiSnapshot; results?: ApiResults; lost?: string }
const g = globalThis as typeof globalThis & { __kairosApiJobs?: Map<string, Bridged> };
const bridged = (g.__kairosApiJobs ??= new Map<string, Bridged>());

export const isApiJob = (jobId: string) => bridged.has(jobId);

async function api<T>(path: string, init?: RequestInit): Promise<{ ok: true; body: T } | { ok: false; status: number; detail: string }> {
  try {
    const res = await fetch(`${API_URL}${path}`, { cache: "no-store", ...init });
    const body = await res.json().catch(() => null);
    if (res.ok) return { ok: true, body: body as T };
    return { ok: false, status: res.status, detail: typeof body?.detail === "string" ? body.detail : `API error ${res.status}.` };
  } catch {
    return { ok: false, status: 0, detail: `Can't reach the Kairos API at ${API_URL}. Start it with: uvicorn api.app:app` };
  }
}

/** Saves the upload, starts the job on the API and adds it to the job list. */
export async function startApiVideoJob(form: FormData, input: Record<string, unknown>): Promise<Job | { problem: string; code: number }> {
  const file = form.get("file") as File;
  if (file.size > 2 * 1024 ** 3) return { problem: "Video must be 2 GB or smaller.", code: 413 };
  const uploadDir = join(REPO, "data", "uploads", randomUUID());
  const source = `source${extname(file.name).toLowerCase()}`;
  await mkdir(uploadDir, { recursive: true });
  await writeFile(join(uploadDir, source), Buffer.from(await file.arrayBuffer()));

  const started = await api<ApiSnapshot>("/jobs", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ source: join(uploadDir, source),
      ...(typeof input.hook_style === "string" && { hook_style: input.hook_style }),
      ...(typeof input.caption_style === "string" && { caption_style: input.caption_style }) }),
  });
  if (!started.ok) return { problem: started.detail, code: started.status || 502 };
  const job = createJob("video", { ...input, local: true, api: true });
  bridged.set(job.id, { apiId: started.body.id, uploadDir, source, snap: started.body });
  return { ...job, ...apiState(started.body) };
}

/** Asks the API for the latest state of every unfinished job. Call before reading the job list. */
export async function refreshApiJobs(): Promise<void> {
  if (!API_URL) return;
  await Promise.all([...bridged.values()].map(async (b) => {
    if (b.lost || b.results || b.snap?.status === "failed") return;
    const snap = await api<ApiSnapshot>(`/jobs/${b.apiId}`);
    if (!snap.ok) {
      // 404: the API keeps jobs in memory, so a restart forgets them. Other errors: keep the last state and retry.
      if (snap.status === 404) b.lost = "The API restarted and lost this job. Upload the video again.";
      return;
    }
    b.snap = snap.body;
    if (snap.body.status === "done") {
      const results = await api<ApiResults>(`/jobs/${b.apiId}/results`);
      if (results.ok) b.results = results.body;
    }
  }));
}

/** Job fields for the store (mock/store.ts local hooks). */
export function apiJobState(job: Job): Pick<Job, "status" | "error" | "stage" | "progress"> | undefined {
  const b = bridged.get(job.id);
  if (!b) return undefined;
  if (b.lost) return { status: "failed", error: b.lost, stage: null, progress: 0 };
  if (!b.snap) return { status: "queued", error: null, stage: null, progress: 0 };
  const state = apiState(b.snap);
  // Done on the API, but the clip list has not arrived yet: stay "running" so the UI keeps polling.
  return state.status === "done" && !b.results ? { ...state, status: "running", stage: "rendering clips", progress: 99 } : state;
}

const readJson = (path: string) => (existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null);

/** Transcript + ranked clips. Clip details (title, scores, reasons) come from clips.json in the API's job folder. */
export function apiJobOutputs(job: Job): Output[] {
  const b = bridged.get(job.id);
  if (!b?.results) return [];
  const dir = join(API_JOBS, b.apiId);
  const u = readJson(join(dir, "understanding.json"));
  const out: Output[] = u ? [{ id: `${job.id}-u`, job_id: job.id, url: "", kind: "understanding", meta: understandingMeta(u) }] : [];
  return [...out, ...apiClipOutputs(job.id, b.source, readJson(join(dir, "clips.json"))?.clips ?? [], b.results)];
}

const SAFE_CLIP = /^clips\/([\w-]+\.(mp4|jpg))$/;

/** /files/<job>/clips/<id>.mp4|jpg streams from the API (Range passed through so the player can seek).
 *  /files/<job>/source.<ext> is the upload, used when a clip failed to render. */
export async function apiFile(jobId: string, path: string, req: Request): Promise<Response | { path: string; size: number; type: string } | null> {
  const b = bridged.get(jobId);
  if (!b) return null;
  if (path === b.source) {
    const full = join(b.uploadDir, b.source);
    if (!existsSync(full)) return Response.json({ detail: "The upload is gone." }, { status: 404 });
    const type = ({ ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm" } as Record<string, string>)[extname(full)] ?? "application/octet-stream";
    return { path: full, size: statSync(full).size, type };
  }
  const m = SAFE_CLIP.exec(path);
  if (!m) return Response.json({ detail: "No such file." }, { status: 404 });
  const range = req.headers.get("range");
  try {
    const res = await fetch(`${API_URL}/jobs/${b.apiId}/clips/${m[1]}`, { cache: "no-store", headers: range ? { range } : {} });
    const headers = new Headers({ "cache-control": "no-store" });
    for (const h of ["content-type", "content-length", "content-range", "accept-ranges"]) {
      const v = res.headers.get(h);
      if (v) headers.set(h, v);
    }
    return new Response(res.body, { status: res.status, headers });
  } catch {
    return Response.json({ detail: "Can't reach the Kairos API." }, { status: 502 });
  }
}
