# Decision Stage: Design

Status: approved by Ahmad. Date: 2026-12-01. Owner: Ahmad (`decision/`).
Agrees with section 9 of `docs/specs/2026-11-17-kairos-system-design.md`, except where this doc says otherwise.

## 1. Intent

Kairos turns one long video into ranked short clips. Understanding (Rameen) writes what is said and
when. Render (Adina) cuts the clips. Decision sits between them: it reads `understanding.json`, picks
the best short clips, ranks them, and writes `clips.json`.

Why now: it is the core of the FYP and nothing exists yet. The goal is the complete pipeline working
end to end first. Evaluation comes after.

## 2. Goals, non-goals, anti-goals

Goals
- `python -m decision <understanding.json> <clips.json>` runs all steps of spec section 9 and writes a
  valid `clips.json` with the top N clips (default 10).
- Clips start and end at sentence ends, so no speaker is cut mid-sentence.
- Works on all three routes: `transcript`, `vision`, `both`.
- Each code step has a unit test. LLM calls are faked in tests.
- Done = green tests plus one live run on a real `understanding.json` (for example
  `data/work/test_talk/understanding.json`; about 60-90 LLM calls, a few cents). The live run proves
  the chosen model accepts the JSON schemas.

Non-goals (later, separate work)
- Evaluation (`eval/decision/`, Kendall tau, TVSum/SumMe). User decision: after the pipeline works.
- Snapping to shot (camera) changes and the `cut_count` signal. Understanding has no `shots` yet.
  User decision: build without them; add when Rameen adds `shots`.
- Showing clips in the web app (runner + UI). Next PR (one feature per PR).
- A shared `shared/llm.py`. Needs all-3 review; do it later. Decision keeps its own small client.

Anti-goals
- The LLM computes the total or the rank. Code computes both (system design section 7).
- Free-form LLM output. Every LLM reply is parsed into a Pydantic model.
- A clip that starts or ends mid-sentence on a video that has word timings.

## 3. Constraints

- File in, file out. Decision does not import `understanding/`, `render/` or `api/`, and does not touch
  the DB.
- Input is validated by `contracts.Understanding`. Output is validated by a new `contracts.ClipList`.
- Genre list is `contracts/genres.py`: `talk, lecture, vlog, gaming, cooking, other, unknown`.
  Rameen's genre classifier is a stub, so today every video comes in as `unknown`.
- LLM: OpenRouter, key in `OPENROUTER_API_KEY` (root `.env`, already present).
- Windows, Python 3.12, `uv run --no-sync`.

## 4. Approaches

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | Full spec pipeline: LLM candidates, snap, signals, LLM judge, weighted total, dedup, pairwise re-rank | More LLM calls (about 60-90 for a 40-minute video); best ranking; matches spec and report | **Chosen by Ahmad** |
| B | One LLM call finds and scores clips; code snaps, ranks, dedups | Fast to build; weaker ranking; parts rebuilt later to reach spec | Rejected: user wants the complete pipeline before eval |

## 5. Data flow

```
understanding.json (+ media.json for audio, optional)
  1 profile   genre -> profile from decision/profiles.yaml (unknown/other -> default)
  2 windows   transcript lines in ~5 min windows, 30 s overlap
  3 propose   LLM per window -> [{start, end, why}]
  4 snap      code: edges to sentence ends; drop lengths outside profile range; merge near-identical
  5 signals   code: words_per_sec, audio_energy
  6 judge     LLM per candidate -> title, hook_text, suggested_caption, 6 scores, reasons
  7 total     code: weighted sum (profile weights)
  8 dedup     code: drop temporal overlap and near-duplicate text
  9 rerank    LLM pairwise on top K, both orders
 10 write     top N -> clips.json
```

Order change from spec: dedup runs **before** pairwise re-rank (spec has it last). Reason: no LLM
calls are spent comparing two copies of the same moment. Result is the same.

## 6. Contract: `contracts/clips.py` (new, needs all-3 review)

Follows system design section 7, with three changes: `signals.cut_count` is optional (null until
shots exist), no `version` field (matches `Understanding`, which has none), `extra="forbid"` like the
other contracts.

```python
class Scores(BaseModel):          # each int 1-10
    hook; self_containment; emotional_peak; pacing; retention_risk; genre_fit

class Signals(BaseModel):
    words_per_sec: float >= 0
    audio_energy: float | None    # 0-1, null when no audio
    cut_count: int | None = None  # null until understanding has shots

class Clip(BaseModel):
    id: str                       # "c01".. in rank order
    rank: int >= 1
    start: float >= 0; end: float > start
    title: str; hook_text: str; suggested_caption: str
    scores: Scores; signals: Signals
    total: float 0-1
    reasons: list[str] (1-5 items)

class ClipList(BaseModel):
    video_id: str; genre: str (check_genre)
    clips: list[Clip]             # sorted by rank, ranks 1..n, no gaps
```

Fixture: `fixtures/fake_clips.json` (2 clips), with a contract test like the existing ones in
`contracts/tests/`. Render needs only `id, start, end, rank`.

## 7. The steps in detail

**Profiles** (`decision/profiles.yaml`): one `default` block plus overrides per genre (`talk`,
`lecture`, `vlog`, `gaming`, `cooking`). Each block has:
- `criteria`: 2-4 lines of text telling the LLM what a good clip is for this genre.
- `min_len`, `max_len` seconds (default 20-60).
- `weights` for the six scores and two signals (`words_per_sec`, `audio_energy`). Weights sum to 1.
- `wps_band`: words-per-second range that scores 1.0 (default 2.2-3.5).
A genre block lists only the keys it changes; the rest comes from `default`.

**Windows**: build lines `[mm:ss] text` from segments. On `vision` route use `visual`; on `both`
use `text` and add `(screen: visual)` when present. Window = ~300 s, step 270 s (30 s overlap).

**Propose**: one LLM call per window. Prompt has profile `criteria`, length range, and the lines.
Reply schema: `{"clips": [{"start": float, "end": float, "why": str}]}`, at most 6 per window.
Starts/ends outside the window are clamped to the window.

**Snap** (pure code, the main TDD target):
- Sentence end = a word whose text ends in `.`, `?` or `!` (after stripping quotes), or the last word
  before a gap of 0.7 s or more, or the last word of the video.
- Start snaps to the start of the first word after the nearest sentence end at or before the
  proposed start (or the first word of the video). End snaps to the end of the nearest sentence-end
  word at or after the proposed end; if that makes it longer than `max_len`, use the nearest one
  before. No words (`vision` route, or empty words): snap to segment edges the same way.
- Drop if length after snapping is outside `[min_len, max_len]`.
- Merge candidates whose snapped start and end both match within 1 s (keep one, join `why`).

**Signals** (code):
- `words_per_sec` = words whose start is inside the clip / clip length. 0 on `vision` route.
- `audio_energy`: read the WAV from `media.json.audio_path` (16-bit PCM, written by ingest) with
  stdlib `wave` + numpy. RMS of the clip, then its percentile rank among RMS of all 1 s blocks of the
  whole video -> 0-1. `media.json` comes from `--media`, else `media.json` next to the input file;
  if neither exists or `has_audio` is false, `audio_energy` is null.

**Judge**: one LLM call per candidate, temperature 0. Prompt has the rubric with anchors (1, 5, 10
for each of the 6 items, in `decision/rubric.md`), the profile `criteria`, and the clip text with
30 s of context before it (marked as context). Reply schema: `title`, `hook_text`,
`suggested_caption`, the six scores, `reasons` (1-5). Calls run in parallel (thread pool, 8 at a
time).

**Total**: each score -> `(s - 1) / 9`; `retention_risk` -> `1 - that`. `words_per_sec` -> 1.0 inside
`wps_band`, falling linearly to 0 at half the low bound and at 1.5x the high bound.
`audio_energy` as is. Total = sum(weight x value). A signal that is null drops out and the other
weights are re-scaled to sum to 1.

**Dedup**: sort by total. Drop a clip if its time overlap with a kept clip is more than 50% of the
shorter clip, or if word-set Jaccard similarity of their text is above 0.6.

**Pairwise re-rank**: top K = 6 after dedup. Each pair asked twice with A and B swapped (15 pairs x
2 = 30 calls). Reply schema `{"winner": "A" | "B", "why": str}`. A win in both orders = 1 point; a
split = 0.5 each. Sort the top K by points, ties by total. Clips below K keep total order.
`total` is not changed by re-rank; only order and `rank`.

**Write**: top N (default 10), `rank` 1..N, `id` `c01`.., validate through `ClipList`, save with
`contracts.save_json`.

## 8. LLM client (`decision/llm.py`)

- `complete_json(model, messages, schema: type[BaseModel]) -> BaseModel` via `httpx` to OpenRouter
  chat completions, `temperature: 0`, `response_format` JSON schema from the Pydantic model.
- OpenRouter strict schemas need every field required and `additionalProperties: false`, so the
  reply models have no optional fields and no defaults.
- Disk cache `data/cache/decision/<sha256(model + messages)>.json`, like `product/generate.py`.
- Retry 429/5xx with backoff 2/4/8 s. Missing key, 401, 402 -> fatal error, stage stops.
- Invalid JSON or schema fail -> retry once, then raise; the caller drops that window or candidate
  and logs it to stderr (system design: "retried once, then the candidate is dropped and logged").
- Model ids live in `decision/config.yaml` (`propose`, `judge`, `pairwise`). Builder picks a current
  OpenRouter text model that supports JSON schema output (a Gemini Flash class model is the default
  expectation: cheap and fast).

## 9. Errors and edge cases

- No segments: write `clips: []` and print a warning. Not an error.
- All candidates dropped (LLM failures or lengths): `clips: []`, warning.
- Video shorter than `min_len`: `clips: []`.
- Fewer than K or N candidates: use what exists.
- Fatal LLM error (no key, no credits): exit 1 with a clear message, no output file.

## 10. Files

```
contracts/clips.py, contracts/__init__.py (export), contracts/tests/test_clips.py   (all-3 review)
fixtures/fake_clips.json                                                            (all-3 review)
decision/__init__.py  __main__.py  run.py  llm.py  snap.py  score.py  rank.py
decision/profiles.yaml  rubric.md  config.yaml  prompts (inline strings in run.py are fine)
decision/tests/
pyproject.toml: add a `decision` extra with httpx and numpy
```
Builder may merge or split modules if fewer files work; keep pure-code steps (snap, score, dedup,
pairwise tally) testable without the LLM.

## 11. Left to the builder

- Exact prompt wording, rubric anchor text and genre criteria text.
- Exact OpenRouter model id.
- Thread pool size and any progress printing.
- Module split inside `decision/`.

## 12. Calls made by Claude (approved by Ahmad 2026-12-01)

- Dedup before re-rank (saves LLM calls).
- Top N = 10, top K for pairwise = 6, window 300 s with 30 s overlap, default length 20-60 s.
- `media.json` optional; audio energy null without it.
- Own LLM client in `decision/`, shared client later.
- Web app integration is the next PR, not this one.
- The `clips.json` contract ships in this PR (it is part of the feature). The PR is marked for
  review by all three because it touches `contracts/` and `fixtures/`.
- `media.json.audio_path` is repo-relative (`contracts/media.py`), resolved against the repo root.
- On the `vision` route, the judge and the text-similarity dedup use the `visual` text.
