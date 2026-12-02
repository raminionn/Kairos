# Video Steps Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The video project page becomes a 4-step flow (Upload, Transcript, Pick clips, Final videos) with Back/Next, and the local runner runs the decision stage so real clips appear.

**Architecture:** The shared `Workspace` gets one optional hook, `renderProject`, that replaces its status + tile grid for one module. Only the video module sets it, so product and carousel do not change. Step logic is a pure function (`features/video/steps.ts`) so it is unit-tested; the UI component only renders it. Ticks live in localStorage.

**Tech Stack:** Next.js (App Router), React, Tailwind, Vitest (node env, `*.test.ts` only).

**Spec:** `docs/specs/2026-12-02-video-steps-design.md`

## Global Constraints
- Reuse the current look: dark cards (`border-line bg-[#13141d]`), lime accents. No new colours, fonts or dependencies.
- While a step runs, show only "Working on it…". No stage names, logs or percentages.
- Product shots and carousel pages must not change.
- Run Vitest from PowerShell with cwd `D:\Projects\Kairos\web` (Git Bash path breaks it).
- Do not run `npm run build` while the dev server runs.

## Review Focus
1. Job finishes with 0 clips: step ③ shows "No good clips found. Try a longer video with speech." and Next stays off. (Task 1 test.)
2. Job fails mid-way: the existing red alert shows; the step bar does not offer steps that never finished. (Task 1 test.)
3. Mock mode (no local runner): no transcript output, 6 clips. Step ② shows "Transcript not available." and the user can still go on to ③. (Task 1 test.)
4. Stored ticks name clip ids that no longer exist: they are ignored. (Task 1 test.)
5. Local clip has `thumb_url: ""`: the tile shows a video frame, not a broken image. (Task 3, manual check.)

---

### Task 1: Step logic

**Files:**
- Create: `web/features/video/steps.ts`
- Test: `web/features/video/steps.test.ts`

**Interfaces:**
- Produces:
  - `type StepId = 1 | 2 | 3 | 4`
  - `interface Steps { done: Record<StepId, boolean>; working: boolean; transcript: Output | null; clips: Output[]; picked: Output[]; furthest: StepId }`
  - `videoSteps(job: Job, outputs: Output[], picks: string[], made: boolean): Steps`
  - `clips` sorted by `meta.rank`; `picked` = clips whose `id` is in `picks`, in rank order.

Rules:
- ① done always (the job exists).
- ② done when an `understanding` output exists, or when `job.status === "done"` (mock has no transcript).
- ③ done when `job.status === "done"`.
- ④ done when `made && picked.length > 0`.
- `working` = job status is `queued` or `running`.
- `furthest` = highest done step + 1, capped at 4; but if a step is not done and the job is not working (failed), cap at the highest done step.

- [ ] **Step 1: Write the failing tests** (`describe("videoSteps")`), with small `job()`/`clip(id, rank)`/`transcript()` builders:
  - running job, no outputs: `done` = `{1:true,2:false,3:false,4:false}`, `working` true, `furthest` 2.
  - running job + transcript: `done[2]` true, `furthest` 3.
  - done job, transcript + clips ranks [2,1]: `clips.map(c=>c.meta.rank)` = `[1,2]`, `done[4]` false, `furthest` 4.
  - done job, no transcript (mock): `done[2]` true, `transcript` null.
  - done job, 0 clips: `done[3]` true, `clips` = `[]`.
  - failed job + transcript: `working` false, `furthest` 2.
  - picks `["x-c2","gone"]` with clips `x-c1`,`x-c2`: `picked.map(c=>c.id)` = `["x-c2"]`.
  - `made` true but picks empty: `done[4]` false.
- [ ] **Step 2: Run** `npx vitest run features/video/steps.test.ts`. Expected: FAIL (module not found).
- [ ] **Step 3: Implement `videoSteps`** in `steps.ts`.
- [ ] **Step 4: Run** the same command. Expected: all pass.
- [ ] **Step 5: Commit** `feat(web): video step logic`.

### Task 2: Local runner runs decision

**Files:**
- Modify: `web/local/local.ts` (add `clipOutputs`)
- Test: `web/local/local.test.ts`
- Modify: `web/local/runner.ts`, `web/app/api/mock/files/[job]/[...path]/route.ts`
- Reference: saved patch `C:/Users/iamah/AppData/Local/Temp/claude/a493ece8e58f12e6/bce464dc-9042-41ff-a589-b1fa061ec956/scratchpad/web-decision-wiring.patch` (tested by hand on 2026-12-02)

**Interfaces:**
- Produces: `clipOutputs(jobId: string, source: string, clips: Clip[]): Output[]` where each output is `{ id: \`${jobId}-${clip.id}\`, job_id, kind: "clip", url: \`/files/${jobId}/${source}#t=${start},${end}\`, meta: { ...clip, thumb_url: "" } }`.

- [ ] **Step 1: Write the failing test** `clipOutputs` maps one clip `{id:"c1", start:3, end:25.5, ...}` for job `v1` and source `source.mp4`: `url` = `/files/v1/source.mp4#t=3,25.5`, `id` = `v1-c1`, `meta.thumb_url` = `""`, `meta.rank` kept.
- [ ] **Step 2: Run** `npx vitest run local`. Expected: FAIL.
- [ ] **Step 3: Implement `clipOutputs`.** Apply the saved patch (`git apply`), then change `runner.ts` to call `clipOutputs` instead of its inline loop. The patch already: chains `python -m decision <dir>/understanding.json <dir>/clips.json` after understanding exits 0, sets `run.stage = "finding clips"`, makes `clips.json` the video done-file, adds mp4/mov/webm types, adds Range (206) support to the file route. Remove the "LOCAL TEST ONLY" comments.
- [ ] **Step 4: Run** `npx vitest run` and `npx tsc --noEmit`. Expected: all pass, no type errors.
- [ ] **Step 5: Commit** `feat(web): local runner runs the decision stage`.

### Task 3: Step page UI

**Files:**
- Modify: `web/features/workspace/workspace.tsx` (one optional hook)
- Create: `web/features/video/components/video-steps.tsx`
- Modify: `web/features/video/video-workspace.tsx`, `web/features/video/components/clip-views.tsx`, `web/features/video/components/transcript-views.tsx`

**Interfaces:**
- Consumes: `videoSteps` (Task 1); clip outputs (Task 2).
- Produces: `ModuleConfig.renderProject?(job: Job, outputs: Output[], open: (o: Output) => void): React.ReactNode`. When set, `Workspace` renders it in place of the busy box and `BatchRow`. The failed alert stays as is.

`VideoSteps({ job, outputs, open })`:
- Ticks: `localStorage["kairos-video-picks-" + job.id]` = `{ picks: string[], made: boolean }`.
- `view` state: `null` follows `steps.furthest`; Back/Next/step-bar clicks set it. Clamp to `furthest`.
- Step bar: 4 pills "Upload", "Transcript", "Pick clips", "Final videos"; done = lime check, current = lime ring, future = muted and disabled. Done steps are buttons.
- Body by step:
  - ① "Uploaded" + file name (`job.input.name`).
  - ② `TranscriptTile` (opens drawer on click); null transcript: "Transcript not available."
  - ③ grid of `ClipTile`; each tile has a tick checkbox (top-right, `aria-label="Pick clip #N"`); clicking the tile opens the drawer. 0 clips: "No good clips found. Try a longer video with speech."
  - ④ grid of picked clips: `<video controls src={fileUrl(url)}>`, title, Download link.
  - Step not done and `working`: shimmer + "Working on it…". Not done and not working: nothing (failed alert shows above).
- Footer: Back (off on ①). Next (off unless current step done and next step reachable). On ③ the Next label is `Make ${picked.length} video(s)` and it sets `made: true`.

`clip-views.tsx`: when `meta.thumb_url` is empty, the tile shows `<video src={fileUrl(url)} muted preload="metadata">` instead of `<img>`; the drawer drops `/ 10` after the total.
`transcript-views.tsx:33`: copy becomes "What the video says, with timestamps."

- [ ] **Step 1:** Add `renderProject` to `ModuleConfig` and the branch in `Workspace`. Set it in `video-workspace.tsx`.
- [ ] **Step 2:** Build `video-steps.tsx` and the two copy/thumb edits.
- [ ] **Step 3: Run** `npx tsc --noEmit`, `npx eslint features local app`, `npx vitest run`. Expected: clean, all pass.
- [ ] **Step 4: Manual check** with `KAIROS_LOCAL=1 npm run dev` (needs PR #8 merged, or the `decision/` folder present): upload a talking video > 1 min; see ② then ③; tick 2 clips; "Make 2 videos"; ④ shows 2 players; Back to ③ keeps ticks; untick one, ④ shows 1. Open a product project: page unchanged. Mock mode (no `KAIROS_LOCAL`): mock video project walks ①–④.
- [ ] **Step 5: Commit** `feat(web): step-by-step video page`, plus the spec and this plan.
