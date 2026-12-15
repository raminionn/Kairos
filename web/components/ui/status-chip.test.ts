import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import type { Job } from "@/lib/api-types";
import { StatusChip, stageText } from "./status-chip";

const job = (over: Partial<Job>) =>
  ({ id: "j", kind: "video", status: "running", stage: "transcribing", progress: 50, error: null, created_at: "", updated_at: "", input: {}, ...over }) as Job;

it("says Processing while running, with the stage in the tooltip and no made-up percent", () => {
  const html = renderToStaticMarkup(createElement(StatusChip, { job: job({}) }));
  expect(html).toContain(">Processing<");
  expect(html).toContain('title="Transcribing…"');
  expect(html).not.toContain("%");
});

it("capitalises the status labels", () => {
  for (const [status, label] of [["queued", "Queued"], ["done", "Done"], ["failed", "Failed"]] as const) {
    expect(renderToStaticMarkup(createElement(StatusChip, { job: job({ status, stage: null }), short: true }))).toContain(`>${label}<`);
  }
});

it("truncates a long error and keeps the full text in a tooltip", () => {
  const error = "Upstream image model returned an unexpected response after three retries";
  const html = renderToStaticMarkup(createElement(StatusChip, { job: job({ status: "failed", stage: null, error }) }));
  expect(html).toContain("truncate");
  expect(html).not.toContain("whitespace-nowrap");
  expect(html).toContain(`title="Failed · ${error}"`);
});

it("writes the stage as a sentence", () => {
  expect(stageText(job({ stage: "finding clips" }))).toBe("Finding clips…");
  expect(stageText(job({ status: "done", stage: null }))).toBeNull();
});
