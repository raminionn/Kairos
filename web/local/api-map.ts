// Pure helpers for the API bridge (KAIROS_API_URL). Maps Adina's api/ responses to the UI contract.
import type { Job, Output } from "@/lib/api-types";
import { clipOutputs } from "./local";

/** GET /jobs/{id} from api/app.py. */
export interface ApiSnapshot {
  id: string;
  status: "queued" | "running" | "done" | "failed";
  error: string | null;
  warnings: string[];
  progress: { stages_done: number; stages_total: number };
  stages: { name: string; status: string; error: string | null }[];
}

/** GET /jobs/{id}/results from api/app.py. */
export interface ApiResults {
  job_id: string;
  warnings: string[];
  clips: { id: string; video_url: string; thumbnail_url: string | null }[];
}

const STAGE_LABEL: Record<string, string> = {
  understanding: "transcribing",
  clip_picking: "finding clips",
  render: "rendering clips",
};

/** API snapshot -> the Job fields the UI reads. */
export function apiState(s: ApiSnapshot): Pick<Job, "status" | "error" | "stage" | "progress"> {
  const { stages_done, stages_total } = s.progress;
  const running = s.stages.find((st) => st.status === "running");
  const progress = s.status === "done" ? 100 : stages_total ? Math.min(99, Math.round((stages_done / stages_total) * 100)) : 0;
  return {
    status: s.status,
    error: s.status === "failed" ? s.error ?? "The job failed." : null,
    stage: s.status === "running" && running ? STAGE_LABEL[running.name] ?? running.name : null,
    progress: s.status === "failed" ? progress : Math.max(progress, s.status === "running" ? 1 : 0),
  };
}

/** clips.json + the API's rendered files -> clip outputs. A clip the API did not render plays the source from start to end. */
export function apiClipOutputs(jobId: string, source: string, clips: { id: string; start: number; end: number; [k: string]: unknown }[],
  results: ApiResults): Output[] {
  const rendered = new Map(results.clips.map((c) => [c.id, c]));
  return clipOutputs(jobId, source, clips, (id) => rendered.has(id)).map((o) => {
    const r = rendered.get(o.id.slice(jobId.length + 1));
    return r?.thumbnail_url && o.kind === "clip" ? { ...o, meta: { ...o.meta, thumb_url: `/files/${jobId}/clips/${r.id}.jpg` } } : o;
  });
}
