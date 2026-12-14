import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { byteRange, carouselBrief, clipOutputs, runStatus, safeJobFile, understandingMeta } from "./local";

const ROOT = resolve("/repo");

describe("safeJobFile", () => {
  it("resolves a file inside the job folder", () => {
    expect(safeJobFile(ROOT, "v1-abc", "understanding.json")).toBe(join(ROOT, "data", "jobs", "v1-abc", "understanding.json"));
  });

  it("refuses paths that leave the job folder", () => {
    for (const p of ["../v2/source.mp4", "../../.env", "a/../../x", "/etc/passwd", "C:\\Windows\\win.ini"]) {
      expect(safeJobFile(ROOT, "v1-abc", p)).toBeNull();
    }
  });

  it("refuses job ids that are not plain ids", () => {
    expect(safeJobFile(ROOT, "../v1", "a.json")).toBeNull();
    expect(safeJobFile(ROOT, "", "a.json")).toBeNull();
  });
});

describe("runStatus", () => {
  it("is running while the process has not exited", () => {
    expect(runStatus({ exitCode: null, outputExists: false, stderrTail: "" })).toEqual({ status: "running", error: null });
  });

  it("is done when the process exits 0 and wrote its output", () => {
    expect(runStatus({ exitCode: 0, outputExists: true, stderrTail: "" })).toEqual({ status: "done", error: null });
  });

  it("fails with the last stderr line on a non-zero exit", () => {
    expect(runStatus({ exitCode: 1, outputExists: false, stderrTail: "Traceback...\nFileNotFoundError: x.mp4\n" }))
      .toEqual({ status: "failed", error: "FileNotFoundError: x.mp4" });
  });

  it("fails when the process exits 0 but wrote nothing", () => {
    expect(runStatus({ exitCode: 0, outputExists: false, stderrTail: "" }))
      .toEqual({ status: "failed", error: "The stage finished without writing its output." });
  });
});

describe("understandingMeta", () => {
  it("keeps what the UI shows and drops word timings", () => {
    const meta = understandingMeta({
      video_id: "v1", duration: 42, route: "transcript", speech_ratio: 0.86, asr_confidence: 0.91,
      genre: "unknown", genre_confidence: 0, words: [{ w: "so", start: 0, end: 0.2 }],
      segments: [{ start: 0.4, end: 3, text: "Welcome back.", visual: null }],
    });
    expect(meta).toEqual({
      duration: 42, route: "transcript", speech_ratio: 0.86, asr_confidence: 0.91, genre: "unknown", genre_confidence: 0,
      word_count: 1, segments: [{ start: 0.4, end: 3, text: "Welcome back.", visual: null }],
    });
  });
});

describe("carouselBrief", () => {
  it("turns the form input and images into kairos_carousel's brief", () => {
    expect(carouselBrief({
      name: "Plan your week", topic: "Plan your week", brand_name: "Flowdesk", primary: "#3b4cca", goal: "tips", theme: "bold",
      problem: "Monday starts with a blank page.", handle: "@flowdesk", cta_button: "Follow",
      stats: [{ value: "4", label: "Tasks" }, { value: "2", label: "Blocks" }],
      points: [{ heading: "List what must ship", detail: "Only work with a deadline." }, { heading: "Review on Friday" }],
    }, { photo: "data:image/png;base64,AA", points: [null, "data:image/png;base64,BB"] })).toEqual({
      brand: { name: "Flowdesk", primary: "#3b4cca", handle: "@flowdesk", photo: "data:image/png;base64,AA" },
      topic: "Plan your week", goal: "tips", theme: "bold", problem: "Monday starts with a blank page.",
      stats: [{ value: "4", label: "Tasks" }, { value: "2", label: "Blocks" }],
      cta: { heading: "", button: "Follow" },
      points: [{ heading: "List what must ship", detail: "Only work with a deadline." }, { heading: "Review on Friday", image: "data:image/png;base64,BB" }],
    });
  });
});

describe("clipOutputs", () => {
  it("plays each clip from the source video between its start and end", () => {
    const [o] = clipOutputs("v1", "source.mp4", [{ id: "c1", rank: 2, start: 3, end: 25.5 }]);
    expect(o.id).toBe("v1-c1");
    expect(o.url).toBe("/files/v1/source.mp4#t=3,25.5");
    expect(o.kind).toBe("clip");
    expect(o.meta).toMatchObject({ rank: 2, thumb_url: "" });
  });

  it("plays the cut file when the clip was cut", () => {
    const clips = [{ id: "c1", start: 3, end: 25.5 }, { id: "c2", start: 30, end: 50 }];
    const urls = clipOutputs("v1", "source.mp4", clips, (id) => id === "c1").map((o) => o.url);
    expect(urls).toEqual(["/files/v1/clips/c1.mp4", "/files/v1/source.mp4#t=30,50"]);
  });
});

describe("byteRange", () => {
  it("reads a normal and an open-ended range", () => {
    expect(byteRange("bytes=0-99", 1000)).toEqual({ start: 0, end: 99 });
    expect(byteRange("bytes=500-", 1000)).toEqual({ start: 500, end: 999 });
    expect(byteRange("bytes=900-5000", 1000)).toEqual({ start: 900, end: 999 });
  });

  it("returns null when there is no usable range header", () => {
    expect(byteRange(null, 1000)).toBeNull();
    expect(byteRange("bytes=-500", 1000)).toBeNull();
  });

  it("marks ranges outside the file as unsatisfiable", () => {
    expect(byteRange("bytes=500-100", 1000)).toBe("invalid");
    expect(byteRange("bytes=1000-", 1000)).toBe("invalid");
  });
});
