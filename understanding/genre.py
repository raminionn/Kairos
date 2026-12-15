"""Genre classifier: ask an LLM (through OpenRouter) which genre a video is, from its segments.

The allowed genres always come from contracts/genres.py. If classification fails (no key, API
error, bad reply), the genre falls back to "unknown" with a warning and the run continues.
Successful results are cached by prompt and model, so the same video is never paid for twice.
"""

import hashlib
import json
import os
import sys
from contextlib import suppress
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import httpx
from pydantic import BaseModel, Field, field_validator

import contracts.genres as genre_list
from contracts import UNKNOWN_GENRE, Segment
from contracts.genres import check_genre
from understanding.config import GENRE, GENRE_CACHE_DIR, GenreSettings
from understanding.openrouter import OpenRouterError, chat, parse_json

GENRE_MAX_TOKENS = 60  # a short JSON reply; also caps the cost of a runaway reply
CACHE_DIR = GENRE_CACHE_DIR  # replaced in tests


@dataclass(frozen=True)
class GenreResult:
    genre: str
    confidence: float
    is_stub: bool = False

    def __post_init__(self) -> None:
        check_genre(self.genre)
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be in [0, 1]")


# Short hints that help the model choose. A genre added to contracts/genres.py without a hint
# is still offered, just without the hint.
GENRE_HINTS: Dict[str, str] = {
    "talk": "people talking: podcast, interview, conversation, commentary to camera",
    "lecture": "teaching: class, tutorial, explainer, presentation",
    "vlog": "personal video: daily life, travel, events, showing what the creator does",
    "gaming": "video game footage: gameplay, game stream, game commentary",
    "cooking": "food: recipe, cooking steps, tasting",
    "other": "anything else: ad, music video, sport, short film",
}


def segment_line(segment: Segment) -> str:
    parts = [p for p in (segment.text, f"(screen: {segment.visual})" if segment.visual else None) if p]
    return f"[{segment.start:.0f}s] " + " ".join(parts)


def cut_line(line: str, limit: int) -> str:
    return line if len(line) <= limit else line[: max(0, limit - 3)] + "..."


def pick_lines(lines: List[str], budget: int) -> List[str]:
    """All lines if they fit; otherwise lines spread evenly over the whole video, within the budget.
    A line that is too long is cut (to half the budget, or the whole budget if it is the only line),
    so one long line can never empty the prompt."""
    if not lines or budget < 4:
        return []
    limit = budget - 1 if len(lines) == 1 else budget // 2 - 1
    lines = [cut_line(line, limit) for line in lines]
    size = [len(line) + 1 for line in lines]
    if sum(size) <= budget:
        return lines
    keep = max(1, int(budget // (sum(size) / len(lines))))
    step = (len(lines) - 1) / max(1, keep - 1)
    picked = sorted({round(i * step) for i in range(keep)}) if keep > 1 else [0]
    while len(picked) > 1 and sum(size[i] for i in picked) > budget:
        picked.pop(len(picked) // 2)  # drop from the middle, keep the start and the end
    chosen, used = set(picked), sum(size[i] for i in picked)
    for i in range(len(lines)):  # fill what is left of the budget
        if i not in chosen and used + size[i] <= budget:
            chosen.add(i)
            used += size[i]
    return [lines[i] for i in sorted(chosen)]


def build_prompt(
    segments: List[Segment],
    duration: float,
    genres: Optional[Sequence[str]] = None,
    settings: GenreSettings = GENRE,
) -> str:
    """Ask which genre the video is, from its transcript text and/or screen descriptions.
    "unknown" is never offered: it is only the fallback when classification fails."""
    offered = [g for g in (genres or genre_list.GENRES) if g != UNKNOWN_GENRE]
    choices = "\n".join(f"- {g}: {GENRE_HINTS[g]}" if g in GENRE_HINTS else f"- {g}" for g in offered)
    lines = pick_lines([segment_line(s) for s in segments], settings.max_prompt_chars)
    content = "\n".join(lines) if lines else "(no transcript or screen description)"
    return (
        "Classify this video into exactly one genre.\n\n"
        f"Genres:\n{choices}\n\n"
        f"Video length: {duration:.0f} seconds. What is said and shown, with start times:\n{content}\n\n"
        'Reply with JSON only: {"genre": "<one of the genre names above>", "confidence": <0 to 1>}'
    )


def call_llm(prompt: str, settings: GenreSettings = GENRE, client: Optional[httpx.Client] = None) -> str:
    """Send the prompt to settings.model through OpenRouter and return the raw reply text."""
    return chat(settings.model, [{"role": "user", "content": prompt}], client, max_tokens=GENRE_MAX_TOKENS)


class GenreReply(BaseModel):
    """What the model must send back. Extra fields (for example a reason) are ignored."""

    genre: str
    confidence: float = Field(ge=0, le=1)

    @field_validator("genre")
    @classmethod
    def _known(cls, value: str) -> str:
        return check_genre(value.strip().lower())


def parse_response(raw: str) -> GenreResult:
    """Read the JSON reply into a GenreResult. Raises ValueError if the reply has no JSON object,
    a genre outside contracts/genres.py, or a confidence outside 0 to 1."""
    reply = parse_json(raw, GenreReply)
    return GenreResult(genre=reply.genre, confidence=round(reply.confidence, 3))


def genre_cache_key(prompt: str, settings: GenreSettings) -> str:
    """The prompt already holds the video's content, so the same video gives the same key."""
    parts = {"prompt": prompt, "model": settings.model, "max_tokens": GENRE_MAX_TOKENS}
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def load_cached_genre(key: str) -> Optional[GenreResult]:
    try:
        data = json.loads((CACHE_DIR / f"{key}.json").read_text(encoding="utf-8"))
        return GenreResult(genre=data["genre"], confidence=float(data["confidence"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None  # missing, damaged, or a genre no longer in contracts/genres.py: ask again


def save_cached_genre(key: str, result: GenreResult) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CACHE_DIR / f"{key}.tmp"
    try:
        tmp.write_text(json.dumps({"genre": result.genre, "confidence": result.confidence}), encoding="utf-8")
        os.replace(tmp, CACHE_DIR / f"{key}.json")
    except OSError:
        with suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise


def estimate_cost(settings: GenreSettings = GENRE) -> float:
    """Estimated dollars for the one genre call per video, without any API call."""
    return (settings.est_tokens_in * settings.price_in_per_mtok
            + settings.est_tokens_out * settings.price_out_per_mtok) / 1_000_000


def fallback(reason: str) -> GenreResult:
    print(f"WARNING   genre classifier failed, using '{UNKNOWN_GENRE}': {reason}", file=sys.stderr)
    return GenreResult(genre=UNKNOWN_GENRE, confidence=0.0)


def classify_genre(segments: List[Segment], duration: float, settings: GenreSettings = GENRE,
                   client: Optional[httpx.Client] = None) -> GenreResult:
    """One LLM call per video. Never raises: any failure gives "unknown" with a warning."""
    if not segments:
        return fallback("no transcript or screen description to classify (no API call made)")
    prompt = build_prompt(segments, duration, settings=settings)
    key = genre_cache_key(prompt, settings)
    cached = load_cached_genre(key)
    if cached is not None:
        return cached
    try:
        result = parse_response(call_llm(prompt, settings, client))
    except (OpenRouterError, ValueError) as e:
        return fallback(str(e).splitlines()[0])  # failures are not cached
    try:
        save_cached_genre(key, result)
    except OSError as e:  # a failed cache write must not lose a paid result
        print(f"WARNING   could not save the genre cache, the next run will call the API again: {e}", file=sys.stderr)
    return result
