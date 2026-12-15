"use client";

import { ArrowLeft, ArrowRight, Check, Download, Upload } from "lucide-react";
import { useState } from "react";
import type { Job, Output } from "@/lib/api-types";
import { fileUrl } from "@/features/jobs/api";
import { stageText } from "@/components/ui/status-chip";
import { videoSteps, type StepId } from "../steps";
import { ClipTile, stayInClip } from "./clip-views";
import { TranscriptTile } from "./transcript-views";

const LABELS: Record<StepId, string> = { 1: "Upload", 2: "Processing", 3: "Pick clips", 4: "Final videos" };
const GRID = "grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4";

interface Saved { picks: string[]; made: boolean }

function load(key: string): Saved {
  try {
    const v = JSON.parse(localStorage.getItem(key) ?? "");
    return { picks: Array.isArray(v?.picks) ? v.picks : [], made: !!v?.made };
  } catch {
    return { picks: [], made: false };
  }
}

/** The video project as 4 steps. Each step shows only its result. Mount with key={job.id}. */
export function VideoSteps({ job, outputs, open }: { job: Job; outputs: Output[]; open(o: Output): void }) {
  const key = `kairos-video-picks-${job.id}`;
  const [saved, setSaved] = useState<Saved>(() => load(key));
  const [view, setView] = useState<StepId | null>(null);
  const steps = videoSteps(job, outputs, saved.picks, saved.made);
  // Step 4 opens only after "Make videos"; until then the last step to show is 3.
  const top: StepId = steps.done[4] ? 4 : (Math.min(steps.furthest, 3) as StepId);
  const step: StepId = view && view <= top ? view : top;
  const n = steps.picked.length;

  function save(next: Saved) {
    setSaved(next);
    localStorage.setItem(key, JSON.stringify(next));
  }
  const toggle = (id: string) =>
    save({ ...saved, picks: saved.picks.includes(id) ? saved.picks.filter((p) => p !== id) : [...saved.picks, id] });
  function next() {
    if (step === 3) save({ ...saved, made: true });
    setView((step + 1) as StepId);
  }
  const canNext = step === 3 ? steps.done[3] && n > 0 : step < top;

  const working = steps.working && (
    <div role="status" className="flex flex-col items-center gap-4 py-10 text-sm text-muted">
      <span className="shimmer h-24 w-full max-w-md rounded-2xl" />
      {stageText(job) ?? "Working on it…"}
    </div>
  );

  return (
    <div className="space-y-6">
      <ol aria-label="Steps" className="flex flex-wrap items-center gap-2">
        {([1, 2, 3, 4] as StepId[]).map((s) => {
          const reachable = s <= top;
          const current = s === step;
          return (
            <li key={s} className="flex items-center gap-2">
              {s > 1 && <span className="h-px w-6 bg-line" aria-hidden />}
              <button type="button" disabled={!reachable} onClick={() => setView(s)} aria-current={current ? "step" : undefined}
                className={`flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-bold transition-colors disabled:cursor-default ${
                  current ? "border-lime bg-lime/10 text-white" : reachable ? "border-line bg-[#13141d] text-white hover:bg-[#171824]" : "border-line text-muted/60"}`}>
                <span className={`grid size-5 place-items-center rounded-full text-[10px] font-black ${steps.done[s] ? "bg-lime text-black" : "bg-white/10"}`}>
                  {steps.done[s] ? <Check className="size-3" aria-hidden /> : s}
                </span>
                {LABELS[s]}
              </button>
            </li>
          );
        })}
      </ol>

      <section aria-label={LABELS[step]} className="min-h-64 rounded-2xl border border-line bg-[#13141d] p-5">
        {step === 1 && (
          <div className="flex items-center gap-3 text-sm">
            <Upload className="size-5 text-lime" aria-hidden />
            <div>
              <p className="font-bold text-white">Uploaded</p>
              <p className="text-xs text-muted">{String(job.input?.name ?? job.id)}</p>
            </div>
          </div>
        )}

        {step === 2 && (steps.transcript?.kind === "understanding" ? (
          <div className={GRID}>
            <button type="button" onClick={() => open(steps.transcript!)} className="cursor-pointer text-left">
              <TranscriptTile output={steps.transcript} />
            </button>
          </div>
        ) : steps.done[2] ? <p className="text-sm text-muted">Transcript not available.</p> : working)}

        {step === 3 && (!steps.done[3] ? working : steps.clips.length === 0 ? (
          <p className="text-sm text-muted">No good clips found. Try a longer video with speech.</p>
        ) : (
          <>
            <p className="mb-4 text-sm text-muted">Tick the clips you want. Click a clip to see why it was picked.</p>
            <div className={GRID}>
              {steps.clips.map((c) => c.kind === "clip" && (
                <div key={c.id} className="relative">
                  <button type="button" onClick={() => open(c)} className="block w-full cursor-pointer text-left">
                    <ClipTile output={c} />
                  </button>
                  <input type="checkbox" checked={saved.picks.includes(c.id)} onChange={() => toggle(c.id)}
                    aria-label={`Pick clip #${c.meta.rank}`}
                    className="absolute top-2.5 right-2.5 size-5 cursor-pointer accent-lime" />
                </div>
              ))}
            </div>
          </>
        ))}

        {step === 4 && (
          <div className={GRID}>
            {steps.picked.map((c) => c.kind === "clip" && (
              <div key={c.id} className="space-y-2">
                <video src={fileUrl(c.url)} controls preload="metadata" onTimeUpdate={stayInClip}
                  className="aspect-[9/16] w-full rounded-2xl border border-line bg-black object-cover" />
                <p className="line-clamp-2 text-xs font-bold text-white">{c.meta.title}</p>
                <a href={fileUrl(c.url.split("#")[0])} download
                  className="inline-flex items-center gap-1.5 rounded-lg bg-lime px-2.5 py-1 text-xs font-bold text-black">
                  <Download className="size-3.5" aria-hidden />Download
                </a>
              </div>
            ))}
          </div>
        )}
      </section>

      <div className="flex justify-between">
        <button type="button" disabled={step === 1} onClick={() => setView((step - 1) as StepId)}
          className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-line bg-white/5 px-4 py-2 text-sm font-medium text-white hover:bg-white/10 disabled:cursor-default disabled:opacity-40">
          <ArrowLeft className="size-4" aria-hidden />Back
        </button>
        {step < 4 && (
          <button type="button" disabled={!canNext} onClick={next}
            className="flex cursor-pointer items-center gap-1.5 rounded-lg bg-lime px-4 py-2 text-sm font-extrabold text-black disabled:cursor-default disabled:opacity-40">
            {step === 3 ? `Make ${n} video${n === 1 ? "" : "s"}` : "Next"}<ArrowRight className="size-4" aria-hidden />
          </button>
        )}
      </div>
    </div>
  );
}
