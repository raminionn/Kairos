import { describe, expect, it } from "vitest";
import { apiClipOutputs, apiState, type ApiSnapshot } from "./api-map";

const snap = (over: Partial<ApiSnapshot>): ApiSnapshot => ({
  id: "abc", status: "running", error: null, warnings: [],
  progress: { stages_done: 1, stages_total: 3 },
  stages: [
    { name: "understanding", status: "done", error: null },
    { name: "clip_picking", status: "running", error: null },
    { name: "render", status: "pending", error: null },
  ],
  ...over,
});

describe("apiState", () => {
  it("maps a running job to its stage and real progress", () => {
    expect(apiState(snap({}))).toEqual({ status: "running", error: null, stage: "finding clips", progress: 33 });
  });

  it("shows queued jobs as queued with no stage", () => {
    expect(apiState(snap({ status: "queued", progress: { stages_done: 0, stages_total: 3 }, stages: [] })))
      .toEqual({ status: "queued", error: null, stage: null, progress: 0 });
  });

  it("passes the API error through for failed jobs", () => {
    expect(apiState(snap({ status: "failed", error: "render failed: no ffmpeg" })))
      .toMatchObject({ status: "failed", error: "render failed: no ffmpeg", stage: null });
  });

  it("is 100 when done", () => {
    expect(apiState(snap({ status: "done", progress: { stages_done: 3, stages_total: 3 } })).progress).toBe(100);
  });
});

describe("apiClipOutputs", () => {
  const clips = [{ id: "c01", start: 10, end: 40, rank: 1 }, { id: "c02", start: 50, end: 80, rank: 2 }];

  it("plays rendered clips from the API and falls back to the source for the rest", () => {
    const out = apiClipOutputs("v1-x", "source.mp4", clips, {
      job_id: "abc", warnings: [], clips: [{ id: "c01", video_url: "/jobs/abc/clips/c01.mp4", thumbnail_url: "/jobs/abc/clips/c01.jpg" }],
    });
    expect(out.map((o) => o.url)).toEqual(["/files/v1-x/clips/c01.mp4", "/files/v1-x/source.mp4#t=50,80"]);
    expect(out.map((o) => (o.kind === "clip" ? o.meta.thumb_url : null))).toEqual(["/files/v1-x/clips/c01.jpg", ""]);
  });
});
