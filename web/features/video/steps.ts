import type { Job, Output } from "@/lib/api-types";

export type StepId = 1 | 2 | 3 | 4;

export interface Steps {
  done: Record<StepId, boolean>;
  working: boolean;
  transcript: Output | null;
  clips: Output[];
  picked: Output[];
  /** The step the page opens on: the first step not done yet (or the last done one if the job failed). */
  furthest: StepId;
}

const rank = (o: Output) => (o.kind === "clip" ? o.meta.rank : 0);

/** Which of Upload / Transcript / Pick clips / Final videos are finished. */
export function videoSteps(job: Job, outputs: Output[], picks: string[], made: boolean): Steps {
  const transcript = outputs.find((o) => o.kind === "understanding") ?? null;
  const clips = outputs.filter((o) => o.kind === "clip").sort((a, b) => rank(a) - rank(b));
  const picked = clips.filter((c) => picks.includes(c.id));
  const finished = job.status === "done";
  const working = job.status === "queued" || job.status === "running";
  const done: Record<StepId, boolean> = { 1: true, 2: !!transcript || finished, 3: finished, 4: made && picked.length > 0 };
  const last = ([4, 3, 2, 1] as StepId[]).find((s) => done[s])!;
  const furthest = (last === 4 || !(working || finished) ? last : last + 1) as StepId;
  return { done, working, transcript, clips, picked, furthest };
}
