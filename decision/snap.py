"""Move proposed clip edges to sentence ends, so no clip cuts a speaker off mid-sentence."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from contracts import Understanding, Word

PAUSE = 0.7  # seconds of silence after a word that also ends a sentence
_CLOSERS = "\"'”’)]"


@dataclass
class Candidate:
    start: float
    end: float
    why: str


def _ends_sentence(words: list[Word], i: int) -> bool:
    if i == len(words) - 1 or words[i + 1].start - words[i].end >= PAUSE:
        return True
    return words[i].w.rstrip(_CLOSERS).endswith((".", "?", "!"))


def boundaries(u: Understanding) -> tuple[list[float], list[float]]:
    """Times where a clip may start and end: sentence ends from word timings, else shot edges,
    else segment edges."""
    if not u.words:
        edges = u.shots or u.segments
        return [s.start for s in edges], [s.end for s in edges]
    w = u.words
    stops = [i for i in range(len(w)) if _ends_sentence(w, i)]
    starts = [w[0].start] + [w[i + 1].start for i in stops if i + 1 < len(w)]
    return starts, [w[i].end for i in stops]


def snap(c: Candidate, starts: list[float], ends: list[float], min_len: float, max_len: float) -> Candidate | None:
    if not starts or not ends:
        return None
    i = bisect_right(starts, c.start) - 1
    start = starts[max(i, 0)]
    j = bisect_left(ends, c.end)
    end = ends[j] if j < len(ends) else None
    if end is None or end - start > max_len:
        k = bisect_right(ends, c.end) - 1
        end = ends[k] if k >= 0 else None
    if end is None or not min_len <= end - start <= max_len:
        return None
    return Candidate(start, end, c.why)


def merge_close(cands: list[Candidate], tol: float = 1.0) -> list[Candidate]:
    """Candidates with both edges within `tol` seconds are one clip; the first one's edges win."""
    out: list[Candidate] = []
    for c in cands:
        same = next((o for o in out if abs(o.start - c.start) <= tol and abs(o.end - c.end) <= tol), None)
        if same:
            same.why = f"{same.why} | {c.why}"
        else:
            out.append(Candidate(c.start, c.end, c.why))
    return out
