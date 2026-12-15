import type { Job } from "@/lib/api-types";

const LABEL: Record<Job["status"], string> = { queued: "Queued", running: "Processing", done: "Done", failed: "Failed" };

const PILL: Record<Job["status"], string> = {
  queued: "border-white/10 bg-white/5 text-muted",
  running: "border-lime/30 bg-lime/10 text-lime",
  done: "border-pass/30 bg-pass/10 text-pass",
  failed: "border-fail/30 bg-fail/10 text-fail",
};

const DOT: Record<Job["status"], string> = {
  queued: "bg-white/40",
  running: "bg-lime animate-pulse",
  done: "bg-pass",
  failed: "bg-fail",
};

/** What the job is doing right now, as a sentence: "Transcribing…". Null when it is not running. */
export function stageText(job: Job): string | null {
  if (job.status === "queued") return "Waiting to start…";
  if (job.status !== "running") return null;
  const s = job.stage ?? "working";
  return `${s[0].toUpperCase()}${s.slice(1)}…`;
}

/** A status pill: Queued, Processing, Done or Failed. `short`: no error text (lists and headers; the page shows it in full). */
export function StatusChip({ job, short = false }: { job: Job; short?: boolean }) {
  const label = LABEL[job.status];
  const title = job.status === "failed" && !short ? `${label} · ${job.error ?? "unknown error"}` : (stageText(job) ?? label);
  return (
    <span title={title}
      className={`inline-flex max-w-full min-w-0 shrink-0 items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${PILL[job.status]}`}>
      <span className={`size-1.5 shrink-0 rounded-full ${DOT[job.status]}`} aria-hidden />
      <span className="truncate">{job.status === "failed" && !short ? title : label}</span>
    </span>
  );
}
