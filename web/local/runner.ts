// Local runner: with KAIROS_LOCAL=1 the fake API runs the real Python stages on this machine.
// Design: docs/specs/2026-11-24-web-local-runner-design.md. Removed when api/ exists.
import { spawn } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { mkdir, rename, writeFile } from "node:fs/promises";
import { extname, join, resolve } from "node:path";
import type { Category, Job, JobKind, Output } from "@/lib/api-types";
import { createJob, setLocalHooks } from "@/mock/store";
import { pointRows, productExtras } from "@/mock/validate";
import { apiJobOutputs, apiJobState } from "./api-bridge";
import { carouselBrief, clipOutputs, runStatus, safeJobFile, understandingMeta } from "./local";

export const LOCAL = process.env.KAIROS_LOCAL === "1";
export const REPO = resolve(process.cwd(), "..");
const PYTHON = process.env.KAIROS_PYTHON ?? join(REPO, ".venv", "Scripts", "python.exe");
const LIMIT = { video: 2 * 1024 ** 3, product: 20 * 1024 ** 2 } as const;
const STAGE = { video: "transcribing", product: "generating", carousel: "building slides" } as const;
const OUTPUT = { video: "clips.json", product: "result.json", carousel: "carousel.pdf" } as const;

interface Run { kind: JobKind; exitCode: number | null; stderr: string; stage?: string }
const g = globalThis as typeof globalThis & { __kairosRuns?: Map<string, Run> };
const runs = (g.__kairosRuns ??= new Map<string, Run>());

const readJson = (path: string | null) => (path && existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null);

setLocalHooks({
  state(job) {
    if (job.input?.api) return apiJobState(job);
    const run = runs.get(job.id);
    if (!run) return undefined;
    const { status, error } = runStatus({
      exitCode: run.exitCode, stderrTail: run.stderr,
      outputExists: existsSync(safeJobFile(REPO, job.id, OUTPUT[run.kind]) ?? ""),
    });
    return { status, error, stage: status === "running" ? (run.stage ?? STAGE[run.kind]) : null, progress: status === "running" ? 50 : status === "done" ? 100 : 0 };
  },
  outputs(job): Output[] {
    if (job.input?.api) return apiJobOutputs(job);
    const run = runs.get(job.id);
    if (!run) return [];
    if (run.kind === "video") {
      const u = readJson(safeJobFile(REPO, job.id, "understanding.json"));
      const out: Output[] = u ? [{ id: `${job.id}-u`, job_id: job.id, url: "", kind: "understanding", meta: understandingMeta(u) }] : [];
      const source = readdirSync(join(REPO, "data", "jobs", job.id)).find((f) => f.startsWith("source.")) ?? "";
      const isCut = (id: string) => run.exitCode !== null && existsSync(join(REPO, "data", "jobs", job.id, "clips", `${id}.mp4`));
      return [...out, ...clipOutputs(job.id, source, readJson(safeJobFile(REPO, job.id, "clips.json"))?.clips ?? [], isCut)];
    }
    if (run.kind === "carousel") {
      const dir = safeJobFile(REPO, job.id, "carousel.pdf");
      if (!dir || !existsSync(dir)) return [];
      const slides = readdirSync(join(REPO, "data", "jobs", job.id)).filter((f) => /^slide-\d+\.png$/.test(f)).sort();
      return [{ id: `${job.id}-pdf`, job_id: job.id, url: `/files/${job.id}/carousel.pdf`, kind: "carousel_pdf",
        meta: { slides: slides.map((f) => `/files/${job.id}/${f}`), downloads: Object.fromEntries((["png", "jpg"] as const)
          .filter((k) => existsSync(join(REPO, "data", "jobs", job.id, `carousel-${k}.zip`)))
          .map((k) => [k, `/files/${job.id}/carousel-${k}.zip`])) } }];
    }
    const r = readJson(safeJobFile(REPO, job.id, "result.json"));
    return (r?.variants ?? []).map((v: { id: string; path: string; attempts: number; repaired: boolean; passed: boolean; checks: never; fail_reasons: string[] }) => ({
      id: `${job.id}-${v.id}`, job_id: job.id, url: v.path ? `/files/${job.id}/${v.path}` : "", kind: "product_image",
      meta: { category: r.category, attempts: v.attempts, repaired: v.repaired, passed: v.passed, checks: v.checks, fail_reasons: v.fail_reasons },
    }));
  },
});

/** Runs ffmpeg into a temp file, then moves it to `out`. Never throws: on failure `out` stays as it was. */
function ffmpeg(args: string[], out: string): Promise<void> {
  const tmp = `${out}.tmp${extname(out)}`;
  return new Promise((done) => {
    const p = spawn("ffmpeg", ["-v", "error", "-y", ...args, tmp], { windowsHide: true });
    p.on("error", () => done());
    p.on("close", (code) => (code === 0 ? rename(tmp, out).then(done, () => done()) : done()));
  });
}

/** Browsers cannot seek in a fragmented mp4 (YouTube downloads), so clip previews stay black.
 *  Rewrite it with the index first. Copies the streams, no re-encode. */
const faststart = (path: string) => ffmpeg(["-i", path, "-c", "copy", "-movflags", "+faststart"], path);

/** Renders each clip in clips.json into clips/<id>.mp4 (1080x1920) and clips/<id>.jpg with the render module.
 *  Never throws: a clip that fails to render has no file, so it falls back to the source video with #t=start,end. */
function renderClips(dir: string, source: string, styles: string[]): Promise<void> {
  return new Promise((done) => {
    const p = spawn(PYTHON, ["-m", "render", join(dir, "clips.json"), dir, "--source", join(dir, source), ...styles],
      { cwd: REPO, windowsHide: true, env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
    p.stderr.on("data", (d: Buffer) => console.error(`[render] ${d.toString().trim()}`));
    p.on("error", () => done());
    p.on("close", () => done());
  });
}

/** Render arguments for the hook and caption looks the user picked (already checked by validateCreate). */
export function renderStyles(input: Record<string, unknown>): string[] {
  const out: string[] = [];
  if (typeof input.hook_style === "string") out.push("--hook-style", input.hook_style);
  if (typeof input.caption_style === "string") out.push("--caption-style", input.caption_style);
  return out;
}

/** Starts a real run. Returns the new job, or an error message for the user. */
export async function startLocalJob(kind: JobKind, form: FormData, input: Record<string, unknown>): Promise<Job | { problem: string; code: number }> {
  const moduleDir = { video: "understanding", product: "product", carousel: "carousel" }[kind];
  if (!existsSync(join(REPO, moduleDir))) return { problem: `The ${moduleDir} module is not on this branch.`, code: 422 };
  const file = kind === "carousel" ? null : (form.get("file") as File);
  const extras = kind === "product" ? productExtras(form, input.category as Category) : [];
  if (file && kind !== "carousel" && [file, ...extras].some((f) => f.size > LIMIT[kind])) {
    return { problem: kind === "video" ? "Video must be 2 GB or smaller." : "Each image must be 20 MB or smaller.", code: 413 };
  }
  if (!existsSync(PYTHON)) return { problem: `Python not found at ${PYTHON}. Set KAIROS_PYTHON.`, code: 500 };

  const job = createJob(kind, { ...input, local: true });
  const dir = join(REPO, "data", "jobs", job.id);
  await mkdir(dir, { recursive: true });
  let args: string[];
  let cwd = REPO;
  const source = file ? `source${extname(file.name).toLowerCase()}` : "";
  if (file) await writeFile(join(dir, source), Buffer.from(await file.arrayBuffer()));

  if (kind === "carousel") {
    // kairos_carousel runs from inside carousel/ (carousel/README.md).
    const uri = async (f: FormDataEntryValue | null) => (f && typeof f !== "string" && f.size > 0
      ? `data:${f.type || "image/png"};base64,${Buffer.from(await f.arrayBuffer()).toString("base64")}` : undefined);
    const images = { photo: await uri(form.get("photo")),
      points: await Promise.all(pointRows(form).map((r) => uri(r.image).then((u) => u ?? null))),
      covers: (await Promise.all(form.getAll("cover_image").map(uri))).filter((u): u is string => !!u) };
    await writeFile(join(dir, "brief.json"), JSON.stringify(carouselBrief(input, images), null, 2));
    args = ["-m", "kairos_carousel", "--brief", join(dir, "brief.json"), "--out", dir];
    cwd = join(REPO, "carousel");
  } else if (kind === "video") {
    if ([".mp4", ".mov"].includes(extname(source))) await faststart(join(dir, source));
    args = ["-m", "understanding.run", join(dir, source), "--id", job.id, "--out", dir];
  } else {
    const images = [source];
    for (const [i, f] of extras.entries()) {
      images.push(`extra${i + 1}${extname(f.name).toLowerCase()}`);
      await writeFile(join(dir, images[i + 1]), Buffer.from(await f.arrayBuffer()));
    }
    const request = { version: 1, category: input.category, images, props: input.props ?? null };
    await writeFile(join(dir, "request.json"), JSON.stringify(request, null, 2));
    args = ["-m", "product", join(dir, "request.json"), join(dir, "result.json")];
  }

  const run: Run = { kind, exitCode: null, stderr: "" };
  runs.set(job.id, run);
  const child = spawn(PYTHON, args, { cwd, windowsHide: true, env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
  child.stderr.on("data", (d: Buffer) => { run.stderr = (run.stderr + d.toString()).slice(-4000); });
  child.on("error", (e) => { run.stderr += `\n${e.message}`; run.exitCode = -1; });
  child.on("close", (code) => {
    if (kind !== "video" || code !== 0) { run.exitCode = code ?? -1; return; }
    // The video job is two stages: understanding, then decision.
    run.stage = "finding clips";
    const next = spawn(PYTHON, ["-m", "decision", join(dir, "understanding.json"), join(dir, "clips.json")],
      { cwd, windowsHide: true, env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
    next.stderr.on("data", (d: Buffer) => { run.stderr = (run.stderr + d.toString()).slice(-4000); });
    next.on("error", (e) => { run.stderr += `
${e.message}`; run.exitCode = -1; });
    next.on("close", async (c) => {
      if (c === 0) { run.stage = "cutting clips"; await renderClips(dir, source, renderStyles(input)); }
      run.exitCode = c ?? -1;
    });
  });
  return job;
}

/** A real file in a local job folder (path, size, type), or null. */
export function readLocalFile(jobId: string, rel: string): { path: string; size: number; type: string } | null {
  if (!runs.has(jobId)) return null;
  const path = safeJobFile(REPO, jobId, rel);
  if (!path || !existsSync(path)) return null;
  const type = ({ ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".json": "application/json", ".pdf": "application/pdf", ".zip": "application/zip", ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm" } as Record<string, string>)[extname(path).toLowerCase()] ?? "application/octet-stream";
  return { path, size: statSync(path).size, type };
}
