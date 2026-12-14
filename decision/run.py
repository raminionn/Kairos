"""Decision stage: understanding.json in, ranked clips.json out (spec docs/specs/2026-12-01-decision-design.md)."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Literal, Optional, TypeVar

import httpx
import yaml
from pydantic import BaseModel

from contracts import Clip, ClipList, MediaInfo, Scores, Signals, Understanding, load_json, save_json
from decision.llm import FatalLLMError, LLMError, complete_json
from decision.rank import Judged, dedup, rerank
from decision.score import Profile, cut_count, load_energy, load_profile, total, words_per_sec
from decision.snap import Candidate, boundaries, merge_close, snap

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path(__file__).with_name("config.yaml")
RUBRIC = Path(__file__).with_name("rubric.md")
CONTEXT_SECONDS = 30
MAX_PROPOSALS = 6

M = TypeVar("M", bound=BaseModel)
Llm = Callable[[str, list[dict], type[M]], M]


# --- LLM reply models (strict: every field required, no defaults)

class Proposal(BaseModel):
    start: float
    end: float
    why: str


class ProposeReply(BaseModel):
    clips: list[Proposal]


class JudgeReply(BaseModel):
    title: str
    hook_text: str
    suggested_caption: str
    scores: Scores
    reasons: list[str]


class PairReply(BaseModel):
    winner: Literal["A", "B"]
    why: str


def load_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _line(seg) -> str:
    if seg.text is not None and seg.visual is not None:
        body = f"{seg.text} (screen: {seg.visual})"
    else:
        body = seg.text if seg.text is not None else seg.visual
    return f"[{seg.start:.1f}] {body}"


def _lines(u: Understanding, start: float, end: float) -> str:
    """Segments that start in [start, end), one line each, with their start time in seconds."""
    return "\n".join(_line(s) for s in u.segments if start <= s.start < end)


def _clip_text(u: Understanding, start: float, end: float) -> str:
    return "\n".join(_line(s) for s in u.segments if s.end > start and s.start < end)


def build_windows(u: Understanding, size: float = 300, overlap: float = 30) -> list[tuple[float, float, str]]:
    windows, start = [], 0.0
    while True:
        windows.append((start, start + size, _lines(u, start, start + size)))
        if start + size >= u.duration:
            return windows
        start += size - overlap


def _default_llm(config: dict) -> Llm:
    client = httpx.Client()
    cache = REPO_ROOT / config["cache_dir"]
    return lambda task, messages, schema: complete_json(config["models"][task], messages, schema, cache, client)


def _energy(input_path: Path, media_path: Optional[Path]):
    """Loudness function from media.json's audio, or None when there is no usable audio."""
    media_path = media_path or Path(input_path).with_name("media.json")
    if not media_path.exists():
        return None
    media = load_json(MediaInfo, media_path)
    if not media.has_audio or not media.audio_path or not (REPO_ROOT / media.audio_path).exists():
        return None
    return load_energy(REPO_ROOT / media.audio_path)


def _dropped(what: str, e: Exception) -> None:
    print(f"warning: {what} dropped: {e}", file=sys.stderr)


def _propose(u: Understanding, profile: Profile, config: dict, llm: Llm, pool) -> list[Candidate]:
    system = (
        "You find moments in a video transcript that work as standalone short vertical clips.\n"
        "Each line starts with its start time in seconds in square brackets.\n"
        f"A clip is {profile.min_len:g}-{profile.max_len:g} seconds long.\n"
        f"Return at most {MAX_PROPOSALS} clips, best first, with start and end in seconds and a short why.\n"
        f"What makes a good clip for this video:\n{profile.criteria}"
    )
    windows = [w for w in build_windows(u, config["window"], config["overlap"]) if w[2]]

    def ask(window):
        start, end, lines = window
        try:
            reply = llm("propose", [{"role": "system", "content": system}, {"role": "user", "content": lines}],
                        ProposeReply)
        except FatalLLMError:
            raise
        except LLMError as e:
            _dropped(f"window {start:g}-{end:g}", e)
            return []
        end = min(end, u.duration)
        clamped = [Candidate(max(p.start, start), min(p.end, end), p.why) for p in reply.clips[:MAX_PROPOSALS]]
        return [c for c in clamped if c.end > c.start]

    return [c for found in pool.map(ask, windows) for c in found]


def _judge(u: Understanding, profile: Profile, cands: list[Candidate], energy, llm: Llm, pool) -> list[Judged]:
    system = f"{RUBRIC.read_text(encoding='utf-8')}\nGenre criteria:\n{profile.criteria}"

    def ask(c: Candidate) -> Optional[Judged]:
        text = _clip_text(u, c.start, c.end)
        context = _lines(u, c.start - CONTEXT_SECONDS, c.start) or "(none)"
        prompt = f"CONTEXT (before the clip, not part of it):\n{context}\n\nCLIP ({c.start:.1f}-{c.end:.1f} s):\n{text}"
        try:
            reply = llm("judge", [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                        JudgeReply)
        except FatalLLMError:
            raise
        except LLMError as e:
            _dropped(f"clip {c.start:g}-{c.end:g}", e)
            return None
        reply.reasons = reply.reasons[:5] or [c.why]
        signals = Signals(
            words_per_sec=round(words_per_sec(u.words, c.start, c.end), 3),
            audio_energy=None if energy is None else round(energy(c.start, c.end), 3),
            cut_count=cut_count(u.shots, c.start, c.end),
        )
        return Judged(c.start, c.end, text, total(reply.scores, signals, profile), reply, signals)

    return [j for j in pool.map(ask, cands) if j is not None]


def _compare(llm: Llm) -> Callable[[Judged, Judged], str]:
    system = ("Two candidate short clips from the same video are shown. Pick the one that would make the "
              "better standalone short: stronger hook, complete idea, more likely watched to the end.")

    def compare(a: Judged, b: Judged) -> str:
        prompt = f"CLIP A: {a.reply.title}\n{a.text}\n\nCLIP B: {b.reply.title}\n{b.text}"
        return llm("pairwise", [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                   PairReply).winner

    return compare


def run(input_path: Path, output_path: Path, config: dict, media_path: Optional[Path] = None,
        llm: Optional[Llm] = None) -> ClipList:
    Path(output_path).unlink(missing_ok=True)  # a failed run must not leave the last run's clips
    u = load_json(Understanding, input_path)
    profile = load_profile(u.genre)
    llm = llm or _default_llm(config)
    starts, ends = boundaries(u)

    with ThreadPoolExecutor(config["workers"]) as pool:
        proposed = _propose(u, profile, config, llm, pool)
        snapped = [s for c in proposed if (s := snap(c, starts, ends, profile.min_len, profile.max_len))]
        cands = merge_close(snapped)
        judged = _judge(u, profile, cands, _energy(input_path, media_path) if cands else None, llm, pool)

    ranked = rerank(dedup(judged), _compare(llm), k=config["top_k"], workers=config["workers"])
    clips = [
        Clip(id=f"c{rank:02d}", rank=rank, start=j.start, end=j.end, title=j.reply.title,
             hook_text=j.reply.hook_text, suggested_caption=j.reply.suggested_caption, scores=j.reply.scores,
             signals=j.signals, total=j.total, reasons=j.reply.reasons)
        for rank, j in enumerate(ranked[: config["top_n"]], start=1)
    ]
    if not clips:
        print("warning: no clips found", file=sys.stderr)
    result = ClipList(video_id=u.video_id, genre=u.genre, clips=clips)
    save_json(result, output_path)
    return result
