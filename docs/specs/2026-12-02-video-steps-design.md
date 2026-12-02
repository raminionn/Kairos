# Video clips: step-by-step flow (design)

Date: 2026-12-02. Owner: Ahmad. Area: `web/` (video tool only).

## Why
The video page now shows one spinner, then a grid of tiles. Users do not see what happens, and they cannot choose clips.
The new page walks the user through four clear steps. Each step shows only its end result, not the technical work.
At the end, the user picks the clips to turn into short videos.

## Goals
- A step bar with four steps: ① Upload, ② Transcript, ③ Pick clips, ④ Final videos.
- Each finished step shows its result:
  - ② the transcript card (exists today),
  - ③ ranked clip cards (exist today), each with a tick box,
  - ④ the chosen clips as videos, ready to download.
- While a step runs, the page shows only a short "working on it…" message. It shows no stage names, logs or percentages.
- The user can go back to any finished step and forward again with **Back** / **Next** buttons and by clicking a done step in the bar.
- **Next** is off until the current step is finished. On step ③, Next reads "Make N videos" and needs at least one tick.
- Going back from ④ to ③ keeps the ticks. Changing the ticks changes ④.

## Non-goals
- Product shots and carousels do not change. They keep the shared Workspace page.
- No new colours, fonts or theme. Reuse the current look (dark, lime accents, current cards).
- No real rendering. That is Adina's render stage.

## Anti-goals
- Do not show the technical work (model names, LLM calls, stage logs).
- Do not break the product or carousel pages.

## Constraints
- Render is not built. Step ④ **fakes it**: each chosen clip plays the source video from `start` to `end` (`#t=start,end`). When Adina's render exists, step ④ shows her files instead.
- The ticks are kept in the browser (localStorage, one key per job). Later, the render API receives them.
- The local runner (`KAIROS_LOCAL=1`) runs `understanding`, then `decision`, and maps `clips.json` to clip outputs. This replaces today's temporary local wiring.
- The mock mode (no local runner) must still work.

## Approaches
- **A. New step page only for video (chosen).** A video-only component replaces the shared Workspace for `kind: "video"`. Small risk. The other tools are not touched.
- B. Add steps to the shared Workspace. All tools change. More work and more risk.
- C. A separate route per step. More pages and more navigation than needed.

Ahmad chose A and added: the user must be able to go Back and Next.

## Release order
1. PR 1: the decision stage (`feat/decision-pipeline`) with DeepSeek as the default model. No web changes.
2. PR 2 (this design): the step page plus the local runner wiring, on its own branch after PR 1 merges.

## Left to the builder
- The exact file split inside `web/features/video/`.
- The empty states (0 clips: "No good clips found. Try a longer video with speech.").
- Fix the score label: `total` is 0–1, so do not show "/ 10".
