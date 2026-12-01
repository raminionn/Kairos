"""Remove duplicate clips, then re-rank the top ones by pairwise comparison."""

import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import combinations
from typing import Any, Callable

from contracts import Signals
from decision.llm import FatalLLMError, LLMError


@dataclass
class Judged:
    start: float
    end: float
    text: str
    total: float
    reply: Any  # the judge's reply (decision.run.JudgeReply)
    signals: Signals


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _same_moment(a: Judged, b: Judged, overlap: float, jaccard: float) -> bool:
    shared = min(a.end, b.end) - max(a.start, b.start)
    if shared > overlap * min(a.end - a.start, b.end - b.start):
        return True
    wa, wb = _words(a.text), _words(b.text)
    return bool(wa | wb) and len(wa & wb) / len(wa | wb) > jaccard


def dedup(items: list[Judged], overlap: float = 0.5, jaccard: float = 0.6) -> list[Judged]:
    """Best total first; a clip that repeats a kept clip's time or words is dropped."""
    kept: list[Judged] = []
    for item in sorted(items, key=lambda i: i.total, reverse=True):
        if not any(_same_moment(item, k, overlap, jaccard) for k in kept):
            kept.append(item)
    return kept


def rerank(
    items: list[Judged], compare: Callable[[Judged, Judged], str], k: int = 6, workers: int = 8
) -> list[Judged]:
    """Re-order the top k (items sorted by total). Each pair is asked in both orders to cancel
    position bias: the same winner twice = 1 point, a split = 0.5 each. compare returns "A" for
    its first argument, "B" for its second."""
    top = items[:k]

    def ask(a: int, b: int) -> int | None:
        """Index of the winner, None when the reply is unusable."""
        try:
            return a if compare(top[a], top[b]) == "A" else b
        except FatalLLMError:
            raise
        except LLMError as e:
            print(f"warning: pairwise comparison dropped: {e}", file=sys.stderr)
            return None

    pairs = list(combinations(range(len(top)), 2))
    with ThreadPoolExecutor(workers) as pool:
        first = list(pool.map(lambda p: ask(p[0], p[1]), pairs))
        second = list(pool.map(lambda p: ask(p[1], p[0]), pairs))

    points = [0.0] * len(top)
    for (a, b), w1, w2 in zip(pairs, first, second):
        if w1 is not None and w1 == w2:
            points[w1] += 1
        else:
            points[a] += 0.5
            points[b] += 0.5
    order = sorted(range(len(top)), key=lambda i: (-points[i], -top[i].total))
    return [top[i] for i in order] + items[k:]
