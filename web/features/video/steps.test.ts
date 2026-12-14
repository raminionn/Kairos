import { describe, expect, it } from "vitest";
import type { Job, JobStatus, Output } from "@/lib/api-types";
import { videoSteps } from "./steps";

const job = (status: JobStatus): Job => ({
  id: "x", kind: "video", status, stage: null, progress: 0, error: null, created_at: "", updated_at: "",
});
const clip = (id: string, rank: number) =>
  ({ id, job_id: "x", url: "", kind: "clip", meta: { rank } }) as unknown as Output;
const transcript = () => ({ id: "x-u", job_id: "x", url: "", kind: "understanding", meta: {} }) as unknown as Output;

describe("videoSteps", () => {
  it("running job with no outputs is on step 2", () => {
    const s = videoSteps(job("running"), [], [], false);
    expect(s.done).toEqual({ 1: true, 2: false, 3: false, 4: false });
    expect(s.working).toBe(true);
    expect(s.furthest).toBe(2);
  });

  it("transcript ready while running moves to step 3", () => {
    const s = videoSteps(job("running"), [transcript()], [], false);
    expect(s.done[2]).toBe(true);
    expect(s.furthest).toBe(3);
  });

  it("done job sorts clips by rank and reaches step 4", () => {
    const s = videoSteps(job("done"), [transcript(), clip("x-c2", 2), clip("x-c1", 1)], [], false);
    expect(s.clips.map((c) => (c.meta as { rank: number }).rank)).toEqual([1, 2]);
    expect(s.done[4]).toBe(false);
    expect(s.furthest).toBe(4);
  });

  it("mock job without a transcript still passes step 2", () => {
    const s = videoSteps(job("done"), [clip("x-c1", 1)], [], false);
    expect(s.done[2]).toBe(true);
    expect(s.transcript).toBeNull();
  });

  it("done job with 0 clips finishes step 3 with no clips", () => {
    const s = videoSteps(job("done"), [transcript()], [], false);
    expect(s.done[3]).toBe(true);
    expect(s.clips).toEqual([]);
  });

  it("failed job stops at the last done step", () => {
    const s = videoSteps(job("failed"), [transcript()], [], false);
    expect(s.working).toBe(false);
    expect(s.furthest).toBe(2);
  });

  it("ignores picks for clips that do not exist", () => {
    const s = videoSteps(job("done"), [clip("x-c1", 1), clip("x-c2", 2)], ["x-c2", "gone"], false);
    expect(s.picked.map((c) => c.id)).toEqual(["x-c2"]);
  });

  it("step 4 needs at least one pick", () => {
    expect(videoSteps(job("done"), [clip("x-c1", 1)], [], true).done[4]).toBe(false);
    expect(videoSteps(job("done"), [clip("x-c1", 1)], ["x-c1"], true).done[4]).toBe(true);
  });
});
