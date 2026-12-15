# Web: Local Runner (real pipelines without the API)

Status: draft for Ahmad's approval. Date: 2026-11-24. Owner: Ahmad (`web/`).

## Intent
Use the real Python stages from the UI now, before Adina's `api/` exists, on Ahmad's machine only.

## Goals / non-goals
- Goal: video upload runs Rameen's `understanding` for real; the UI shows its result.
- Goal: product upload runs `product` for real when that module is present.
- Goal: carousel runs Adina's `kairos_carousel` for real.
- Non-goal: queue, database, multi-user, deployment. Those are `api/`'s job.
- Anti-goal: mixing real and fake results in one view without saying which is which.

## Approaches
| | Approach | Decision |
|---|---|---|
| A | Fake API spawns the real CLIs when `KAIROS_LOCAL=1` | **Chosen** (Ahmad) |
| B | Build FastAPI `api/` now | Rejected: Adina's folder, most work |
| C | Wait for the API | Rejected: no real runs for weeks |

## Design
- Switch: server env `KAIROS_LOCAL=1` (in `web/.env.local`). Off = today's mock, unchanged.
- Python: `KAIROS_PYTHON`, default `<repo>/.venv/Scripts/python.exe`. Repo root = `web/..`.
- Job folder: `data/jobs/<job_id>/` as in system design section 6. Upload saved as `source.<ext>`.
- Video: `python -m understanding.run data/jobs/<id>/source.<ext> --id <id> --out data/jobs/<id>`.
  Status comes from the process: running while alive; `done` when it exits 0 and
  `understanding.json` exists; `failed` with the last stderr line otherwise.
  Output: one `understanding` output (route, genre, language, duration, segments).
  The video workspace shows it as "Transcript" with the note "Clips appear when the decision
  stage is built." No mock clips are shown for local jobs.
- Product: only when `<repo>/product/` exists, else 422 "The product module is not on this branch."
  Writes `request.json` (contract `ProductRequest`), runs `python -m product request.json result.json`,
  maps `result.json` variants to `product_image` outputs.
- Carousel (added 2026-11-25, after Adina's `carousel/` merged): the form sends brand name, colour,
  topic, goal, 1 to 5 key points and an optional problem. The runner writes `brief.json`
  (`carousel/README.md` format) and runs `python -m kairos_carousel --brief brief.json --out data/jobs/<id>`
  from inside `carousel/`. Output: `carousel.pdf` plus `slide-NN.png`, shown in the slide viewer.
- Files: in local mode `/files/<job>/<path>` reads from `data/jobs/<job>/`, path must stay inside that
  folder (no `..`). Upload limits: video 2 GB, image 20 MB.
- Types: `Output.kind` gains `"understanding"`. The real API needs the same kind; tell Adina.

## Verification
- Unit tests (Vitest): status from process state; path confinement; `understanding.json` to output mapping.
- Manual: upload `data/videos/test_talk.mp4` with `KAIROS_LOCAL=1`; the transcript shows in the UI.

## Left to the builder
Process bookkeeping details, the transcript panel layout.

## API bridge (added 2026-12-15)
Video jobs can run on Adina's FastAPI app (`api/`) instead of the CLIs. The UI is unchanged.
- Switch: `KAIROS_API_URL=http://127.0.0.1:8000` in `web/.env.local`. It wins over `KAIROS_LOCAL` for video;
  product and carousel still use the local runner or the mock.
- Start the API from the repo root: `uvicorn api.app:app --port 8000`, then `npm run dev` in `web/`.
- Upload is saved to `data/uploads/<uuid>/source.<ext>`; the web server sends that path to `POST /jobs`.
- Status, stage and progress come from `GET /jobs/{id}`. Clips come from `GET /jobs/{id}/results`;
  clip videos and thumbnails stream through `/files/<job>/clips/...` from `GET /jobs/{id}/clips/{name}`.
- Titles, scores and the transcript are read from `jobs/<api id>/clips.json` and `understanding.json`
  (`KAIROS_API_JOBS` to override), because the API does not return them yet. Both servers must run on the
  same machine. Asking Adina for an endpoint that returns them would remove this.
- The API keeps jobs in memory: after it restarts, open jobs show "The API restarted and lost this job."
- Code: `web/local/api-bridge.ts` (I/O), `web/local/api-map.ts` (pure mapping, tested).
