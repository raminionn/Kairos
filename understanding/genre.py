"""Genre classifier: ask an LLM (through OpenRouter) which genre a video is, from its segments.

STUB: classify_genre returns "unknown" with confidence 0 and is_stub=True. To build the real
version, implement call_llm and parse_response, then make classify_genre use them.
The allowed genres always come from contracts/genres.py.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import contracts.genres as genre_list
from contracts import UNKNOWN_GENRE, Segment
from contracts.genres import check_genre
from understanding.config import GENRE, GenreSettings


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


def pick_lines(lines: List[str], budget: int) -> List[str]:
    """All lines if they fit; otherwise lines spread evenly over the whole video, within the budget."""
    if sum(len(line) + 1 for line in lines) <= budget:
        return lines
    average = sum(len(line) + 1 for line in lines) / len(lines)
    keep = max(1, int(budget // average))
    step = (len(lines) - 1) / max(1, keep - 1)
    picked = [lines[round(i * step)] for i in range(keep)] if keep > 1 else [lines[0]]
    while picked and sum(len(line) + 1 for line in picked) > budget:
        picked.pop(len(picked) // 2)  # drop from the middle, keep the start and the end
    return picked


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


def call_llm(prompt: str, settings: GenreSettings = GENRE) -> str:
    """Send the prompt to settings.model through OpenRouter (key from OPENROUTER_API_KEY in .env)
    and return the raw text reply."""
    raise NotImplementedError("the LLM call is not built yet")


def parse_response(raw: str) -> GenreResult:
    """Read the JSON reply into a GenreResult. A genre outside contracts/genres.py must be rejected."""
    raise NotImplementedError("response parsing is not built yet")


def classify_genre(segments: List[Segment], duration: float, settings: GenreSettings = GENRE) -> GenreResult:
    """Real version:
        return parse_response(call_llm(build_prompt(segments, duration, settings=settings), settings))
    """
    return GenreResult(genre=UNKNOWN_GENRE, confidence=0.0, is_stub=True)
