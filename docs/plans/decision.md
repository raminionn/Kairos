# Decision Stage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `python -m decision <understanding.json> <clips.json>` picks, scores, ranks and writes the top 10 short clips of a video.

**Architecture:** File in, file out stage. Pure-code steps (snap, signals, total, dedup, pairwise tally) live in small modules with unit tests. LLM steps (propose, judge, pairwise) go through one small OpenRouter client; `run()` takes an injectable `llm` callable so tests never call the network.

**Tech Stack:** Python 3.12, Pydantic v2, httpx, numpy, stdlib `wave`, PyYAML, pytest. Run everything with `uv run --no-sync` from `D:\Projects\Kairos`.

**Spec:** `docs/specs/2026-12-01-decision-design.md`

## Global Constraints

- Decision does not import `understanding/`, `render/`, `api/`, and does not touch a DB.
- Input via `contracts.load_json(Understanding, path)`; output via `contracts.save_json(ClipList, path)`.
- Genres from `contracts/genres.py`: `talk, lecture, vlog, gaming, cooking, other, unknown`; `unknown`/`other` use the `default` profile.
- LLM: OpenRouter chat completions, key `OPENROUTER_API_KEY`, temperature 0, JSON-schema replies; reply models have no optional fields and no defaults (strict schema).
- Code computes `total` and `rank`, never the LLM. `total` is not changed by re-rank.
- Defaults: top N = 10, top K = 6, window 300 s, overlap 30 s, clip length 20-60 s, wps band 2.2-3.5, dedup overlap > 50% of shorter clip or Jaccard > 0.6.
- Dedup runs before pairwise re-rank (approved).
- No shot snapping, `cut_count` always null.
- Commits: Conventional Commits, subject ≤ 50 chars, no Claude co-author trailer (team rule). Do not push.
- Never use PowerShell `Set-Content` on source files.

## Review Focus

1. No API key / 401 / 402 during a run: exit 1 with a clear message, no output file written. (Task 6)
2. LLM proposes start/end outside its window, or end ≤ start: clamp to window, drop if still invalid, no crash. (Task 6)
3. Video with no segments, or shorter than `min_len`: writes `clips: []`, exit 0. (Task 6)
4. `media.json` missing or `has_audio: false`: `audio_energy` null and the other weights re-scaled to sum to 1. (Tasks 4, 6)
5. Sentence-end words with trailing quotes or brackets (`done."`, `why?)`) count as sentence ends. (Task 3)

---

### Task 1: `clips.json` contract

**Files:**
- Create: `contracts/clips.py`, `fixtures/fake_clips.json`
- Modify: `contracts/__init__.py` (export `ClipList, Clip, Scores, Signals`)
- Test: `contracts/tests/test_contracts.py` (append)

**Interfaces:**
- Produces: `Scores(hook, self_containment, emotional_peak, pacing, retention_risk, genre_fit: int 1-10)`, `Signals(words_per_sec: float>=0, audio_energy: float|None 0-1, cut_count: int|None = None)`, `Clip(id, rank>=1, start>=0, end, title, hook_text, suggested_caption, scores, signals, total 0-1, reasons: list[str] 1-5)`, `ClipList(video_id, genre, clips)`. All `extra="forbid"`. `ClipList.genre` validated by `check_genre`. Fields per spec section 6.

- [ ] **Step 1: Write failing tests**

```python
def clips_data(**changes):
    data = json.loads((FIXTURES / "fake_clips.json").read_text(encoding="utf-8"))
    data.update(changes)
    return data

def test_clips_fixture_loads():
    c = load_json(ClipList, FIXTURES / "fake_clips.json")
    assert [x.rank for x in c.clips] == [1, 2]

def test_clip_end_after_start():
    d = clips_data(); d["clips"][0]["end"] = d["clips"][0]["start"]
    with pytest.raises(ValidationError): ClipList.model_validate(d)

def test_clip_score_range():
    d = clips_data(); d["clips"][0]["scores"]["hook"] = 11
    with pytest.raises(ValidationError): ClipList.model_validate(d)

def test_ranks_must_be_1_to_n_in_order():
    d = clips_data(); d["clips"][1]["rank"] = 3
    with pytest.raises(ValidationError): ClipList.model_validate(d)

def test_clips_genre_checked():
    with pytest.raises(ValidationError): ClipList.model_validate(clips_data(genre="podcast"))

def test_cut_count_defaults_null():
    d = clips_data(); d["clips"][0]["signals"].pop("cut_count", None)
    assert ClipList.model_validate(d).clips[0].signals.cut_count is None
```

- [ ] **Step 2:** Run `uv run --no-sync pytest contracts -q`. Expected: FAIL (import error).
- [ ] **Step 3:** Write `contracts/clips.py` and `fixtures/fake_clips.json` (video_id `fake_001`, genre `unknown`, 2 clips inside 0-42 s of `fake_understanding_transcript.json`, ids `c01`,`c02`). `ClipList` model validator: ranks equal `1..len(clips)` in list order.
- [ ] **Step 4:** Run `uv run --no-sync pytest contracts -q`. Expected: all pass.
- [ ] **Step 5:** Commit `feat(contracts): add clips.json contract`.

---

### Task 2: OpenRouter JSON client

**Files:**
- Create: `decision/__init__.py` (empty), `decision/llm.py`, `decision/config.yaml`, `decision/tests/__init__.py`, `decision/tests/test_llm.py`
- Modify: `pyproject.toml` (add `decision = ["httpx", "numpy"]` to optional-dependencies)

**Interfaces:**
- Produces: `class LLMError(Exception)`, `class FatalLLMError(LLMError)`, `complete_json(model: str, messages: list[dict], schema: type[M], cache_dir: Path, client: httpx.Client | None = None) -> M`, module-level `_sleep = time.sleep` (patched in tests).
- `config.yaml` keys: `models: {propose, judge, pairwise}` (default `google/gemini-2.5-flash` for all three; the live run in Task 7 confirms it), `cache_dir: data/cache/decision`, `top_n: 10`, `top_k: 6`, `window: 300`, `overlap: 30`, `workers: 8`.

Behaviour: POST `https://openrouter.ai/api/v1/chat/completions` with `temperature: 0` and `response_format: {"type": "json_schema", "json_schema": {"name": schema.__name__, "strict": true, "schema": schema.model_json_schema()}}`. Parse `choices[0].message.content` with `schema.model_validate_json`. Cache file `<cache_dir>/<sha256(model + json.dumps(messages, sort_keys=True) + schema name)>.json` holds the raw content; a cache hit skips the network. 429/5xx/network error: retry after 2, 4, 8 s, then `LLMError`. Missing key, 401, 402: `FatalLLMError` at once. Invalid JSON or schema fail: one more call, then `LLMError`. Follow the style of `product/generate.py`.

- [ ] **Step 1: Write failing tests** (use `httpx.MockTransport`; `monkeypatch` the key and `decision.llm._sleep`)

```python
class Reply(BaseModel):
    answer: str

def test_returns_parsed_model_and_caches(tmp_path): # 1 network call, 2nd call served from cache
    ...; assert r.answer == "x"; assert calls == 1
def test_missing_key_is_fatal(tmp_path, monkeypatch): # delenv -> raises FatalLLMError
def test_402_is_fatal(tmp_path):                      # no retry, FatalLLMError
def test_429_retries_then_succeeds(tmp_path):         # [429, 200] -> answer, sleeps == [2]
def test_bad_json_retried_once_then_error(tmp_path):  # two bad replies -> LLMError, calls == 2
def test_request_has_temperature_0_and_strict_schema(tmp_path)
```

- [ ] **Step 2:** Run `uv run --no-sync pytest decision/tests/test_llm.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement `decision/llm.py`, add `config.yaml` and the pyproject extra.
- [ ] **Step 4:** Run the same command. Expected: 6 passed.
- [ ] **Step 5:** Commit `feat(decision): add OpenRouter JSON client`.

---

### Task 3: Snap to sentence ends

**Files:**
- Create: `decision/snap.py`, `decision/tests/test_snap.py`

**Interfaces:**
- Consumes: `contracts.Understanding`, `contracts.Word`.
- Produces: `@dataclass Candidate(start: float, end: float, why: str)`; `boundaries(u: Understanding) -> tuple[list[float], list[float]]` (allowed starts, allowed ends, both sorted); `snap(c: Candidate, starts: list[float], ends: list[float], min_len: float, max_len: float) -> Candidate | None`; `merge_close(cands: list[Candidate], tol: float = 1.0) -> list[Candidate]`.

Rules (spec section 7, Snap):
- Sentence end word: text, stripped of trailing `"'”’)]` characters, ends with `.`, `?` or `!`; or next word starts ≥ 0.7 s after this word ends; or last word.
- With words: starts = first word's start + start of each word after a sentence end; ends = end of each sentence-end word. Without words (vision route or empty): starts = segment starts, ends = segment ends.
- `snap`: start = largest allowed start ≤ c.start (else smallest start). End = smallest allowed end ≥ c.end; if that gives length > max_len, the largest allowed end ≤ c.end. Return None if no end > start or length outside `[min_len, max_len]`.
- `merge_close`: two candidates whose starts and ends both differ ≤ tol become one; `why` joined with `" | "`.

- [ ] **Step 1: Write failing tests**

```python
def test_period_question_exclaim_and_quotes_end_sentences():  # "done.\"" "why?)" "wow!" -> ends
def test_long_pause_ends_sentence():                         # gap 0.8 s -> end; gap 0.5 s -> not
def test_snap_moves_start_back_and_end_forward():
    # words form sentences ending at 10.0, 30.0, 52.0; next starts at 10.2, 30.3
    assert snap(Candidate(12, 48, "w"), starts, ends, 20, 60) == Candidate(10.2, 52.0, "w")
def test_snap_end_falls_back_when_too_long():                # forward end gives 70 s -> uses earlier end
def test_snap_drops_out_of_range():                          # 8 s clip with min 20 -> None
def test_vision_route_uses_segment_edges():
def test_merge_close_joins_why():
```

- [ ] **Step 2:** Run `uv run --no-sync pytest decision/tests/test_snap.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement `decision/snap.py`.
- [ ] **Step 4:** Run the same command. Expected: all pass.
- [ ] **Step 5:** Commit `feat(decision): snap clips to sentence ends`.

---

### Task 4: Profiles, signals, total

**Files:**
- Create: `decision/score.py`, `decision/profiles.yaml`, `decision/tests/test_score.py`

**Interfaces:**
- Consumes: `contracts.Scores`, `contracts.Signals`, `contracts.Word`, `contracts.MediaInfo`.
- Produces: `@dataclass Profile(criteria: str, min_len: float, max_len: float, weights: dict[str, float], wps_band: tuple[float, float])`; `load_profile(genre: str, path: Path = PROFILES) -> Profile`; `words_per_sec(words: list[Word], start: float, end: float) -> float`; `load_energy(wav_path: Path) -> Callable[[float, float], float]`; `wps_value(wps: float, band: tuple[float, float]) -> float`; `total(scores: Scores, signals: Signals, profile: Profile) -> float`.

`profiles.yaml`: `default` block (criteria text, `min_len: 20`, `max_len: 60`, `wps_band: [2.2, 3.5]`, `weights` with keys `hook, self_containment, emotional_peak, pacing, retention_risk, genre_fit, words_per_sec, audio_energy`, sum 1) plus partial blocks for `talk, lecture, vlog, gaming, cooking` (criteria text at minimum). `load_profile` merges genre block over default and raises if weights do not sum to 1 (±0.001).

`load_energy`: read 16-bit PCM WAV with `wave` + numpy (mix channels to mono); RMS per 1 s block of the whole file; returned function gives the percentile rank (0-1) of the clip's RMS among block RMS values.

`wps_value`: 1.0 inside band; linear to 0 at `band[0] / 2` and at `band[1] * 1.5`; 0 beyond.

`total`: scores → `(s - 1) / 9`, `retention_risk` → `1 - that`; signals `words_per_sec` → `wps_value`, `audio_energy` as is; null signal drops out and remaining weights re-scale to sum 1. Round to 4 places.

- [ ] **Step 1: Write failing tests**

```python
def test_unknown_genre_uses_default():
def test_genre_block_overrides_only_its_keys():
def test_weights_must_sum_to_one(tmp_path):        # bad yaml -> ValueError
def test_words_per_sec_counts_words_starting_inside():
def test_wps_value_band_and_falloff():
    assert wps_value(3.0, (2.2, 3.5)) == 1.0
    assert wps_value(1.1, (2.2, 3.5)) == 0.0
    assert wps_value(1.65, (2.2, 3.5)) == pytest.approx(0.5)
def test_energy_loud_part_ranks_high(tmp_path):     # write wav: 5 s quiet + 5 s loud; at(5, 10) > 0.8, at(0, 5) < 0.2
def test_total_all_tens_low_risk_is_high():          # all 10, retention_risk 1, perfect signals -> 1.0
def test_total_null_energy_rescales_weights():       # same scores, energy None -> still in 0-1 and == expected
```

- [ ] **Step 2:** Run `uv run --no-sync pytest decision/tests/test_score.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement `decision/score.py` and `decision/profiles.yaml`.
- [ ] **Step 4:** Run the same command. Expected: all pass.
- [ ] **Step 5:** Commit `feat(decision): add genre profiles and scoring`.

---

### Task 5: Dedup and pairwise re-rank

**Files:**
- Create: `decision/rank.py`, `decision/tests/test_rank.py`

**Interfaces:**
- Consumes: `contracts.Signals`.
- Produces: `@dataclass Judged(start: float, end: float, text: str, total: float, reply: Any, signals: Signals)` (`reply` is the judge reply model from Task 6); `dedup(items: list[Judged], overlap: float = 0.5, jaccard: float = 0.6) -> list[Judged]`; `rerank(items: list[Judged], compare: Callable[[Judged, Judged], str], k: int = 6, workers: int = 8) -> list[Judged]`.

`dedup`: sort by total, descending; keep a clip unless its time overlap with a kept clip > `overlap` × shorter length, or word-set Jaccard (lowercase, letters/digits only) > `jaccard`.

`rerank`: takes items already sorted by total. For each pair (a, b) in the top k: `compare(a, b)` and `compare(b, a)` (returns `"A"` or `"B"`, meaning first or second argument), run in a thread pool. Both calls pick the same clip → 1 point to it; split → 0.5 each. Sort top k by points, desc, ties by total; append the rest unchanged. A compare that raises `LLMError` counts as a split (logged to stderr); `FatalLLMError` propagates.

- [ ] **Step 1: Write failing tests**

```python
def test_dedup_drops_big_overlap_keeps_higher_total():
def test_dedup_keeps_small_overlap():                  # 40% overlap kept
def test_dedup_drops_near_duplicate_text():
def test_rerank_consistent_winner_moves_up():          # compare always prefers clip with "best" in text
def test_rerank_position_bias_is_a_split():            # compare always returns "A" -> order by total unchanged
def test_rerank_only_top_k_and_calls_count():          # 8 items, k=6 -> 30 compare calls, items 7-8 unchanged
def test_rerank_llm_error_is_split():
```

- [ ] **Step 2:** Run `uv run --no-sync pytest decision/tests/test_rank.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement `decision/rank.py`.
- [ ] **Step 4:** Run the same command. Expected: all pass.
- [ ] **Step 5:** Commit `feat(decision): dedup and pairwise re-rank`.

---

### Task 6: Pipeline, prompts and CLI

**Files:**
- Create: `decision/run.py`, `decision/__main__.py`, `decision/rubric.md`, `decision/tests/test_run.py`

**Interfaces:**
- Consumes: everything from Tasks 1-5.
- Produces:
  - Reply models (strict, no defaults): `Proposal(start: float, end: float, why: str)`, `ProposeReply(clips: list[Proposal])` (max 6 used), `JudgeReply(title: str, hook_text: str, suggested_caption: str, scores: Scores, reasons: list[str])`, `PairReply(winner: Literal["A", "B"], why: str)`.
  - `Llm = Callable[[str, list[dict], type[M]], M]` (task name `"propose" | "judge" | "pairwise"`, messages, schema).
  - `build_windows(u: Understanding, size: float = 300, overlap: float = 30) -> list[tuple[float, float, str]]` → (start, end, lines). Lines `[mm:ss] text`; vision route uses `visual`; both route appends ` (screen: visual)` when present. Videos shorter than `size` → one window.
  - `load_config(path: Path = CONFIG) -> dict`.
  - `run(input_path: Path, output_path: Path, config: dict, media_path: Path | None = None, llm: Llm | None = None) -> ClipList`. `llm=None` → wraps `complete_json` with `config["models"][task]` and `config["cache_dir"]`.
  - `__main__`: `python -m decision <understanding> <clips> [--media PATH] [--config PATH] [--top N]`; `load_dotenv(Path.cwd() / ".env")`; `FatalLLMError` → `error: ...` on stderr, exit 1.

Flow in `run`: load + profile → windows → propose (thread pool) → clamp each proposal to its window, drop end ≤ start → `boundaries` + `snap` + `merge_close` → signals (`words_per_sec`; energy from `media_path`, else `media.json` beside input, else null; resolve `audio_path` against repo root; `has_audio: false` → null) → judge each (thread pool; prompt = `rubric.md` + profile criteria + 30 s context lines marked `CONTEXT` + clip lines) → `total` → `dedup` → `rerank` with a `compare` that calls `llm("pairwise", ...)` → top N → `Clip(id=f"c{rank:02d}", ...)` → `save_json(ClipList)`. A window or candidate whose `LLMError` survives the client's retry is dropped with a line on stderr. Empty result writes `clips: []` and prints a warning. `FatalLLMError` propagates (no file written).

`rubric.md`: the six items, each with anchors for 1, 5 and 10 (exact wording left to the builder; `retention_risk` 10 = viewers likely to swipe away).

- [ ] **Step 1: Write failing tests** (fake `llm` built from dicts; use `fixtures/fake_understanding_transcript.json` and small in-test `Understanding` objects with 3-4 minutes of words)

```python
def test_end_to_end_writes_valid_clips(tmp_path):        # fake propose/judge/pairwise -> ClipList on disk, ranks 1..n, ids c01..
def test_total_computed_by_code_not_llm(tmp_path):       # judge scores differ -> order follows total()
def test_proposal_outside_window_is_clamped(tmp_path):   # start -5, end 9999 -> clip within video
def test_inverted_proposal_dropped(tmp_path):            # end < start -> no clip, no crash
def test_no_segments_writes_empty(tmp_path):             # clips == [], file exists
def test_short_video_writes_empty(tmp_path):             # 10 s video, min_len 20 -> []
def test_missing_media_gives_null_energy(tmp_path):
def test_fatal_llm_error_writes_nothing(tmp_path):       # llm raises FatalLLMError -> raises, no output file
def test_judge_error_drops_only_that_candidate(tmp_path):
def test_windows_overlap_and_vision_lines():
def test_top_n_limits_output(tmp_path):
```

- [ ] **Step 2:** Run `uv run --no-sync pytest decision/tests/test_run.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement `decision/run.py`, `decision/__main__.py`, `decision/rubric.md`.
- [ ] **Step 4:** Run `uv run --no-sync pytest decision contracts -q`. Expected: all pass.
- [ ] **Step 5:** Commit `feat(decision): wire pipeline and CLI`.

---

### Task 7: Live run and full check

**Files:** none new (fix only what the run exposes; commit fixes as `fix(decision): ...`).

- [ ] **Step 1:** Pick the longest real input: `ls data/jobs/*/understanding.json data/work/*/understanding.json` and choose the one with the largest `duration` (prefer ≥ 5 min).
- [ ] **Step 2:** Run `uv run --no-sync python -m decision <that understanding.json> data/cache/decision-live/clips.json`. Expected: exit 0, `clips.json` validates, every clip 20-60 s, clip starts/ends match word boundaries, titles readable. If the model rejects the strict schema, change the model id in `config.yaml` and re-run.
- [ ] **Step 3:** Run it again. Expected: finishes in seconds from cache, same output.
- [ ] **Step 4:** Run `uv run --no-sync pytest -q` from the repo root. Expected: all pass, nothing else broken.
- [ ] **Step 5:** Commit any fixes. Update `HANDOFF.md` state (scratch file, not committed). Do not push.
