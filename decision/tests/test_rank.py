import threading

import pytest

from contracts import Signals
from decision.llm import FatalLLMError, LLMError
from decision.rank import Judged, dedup, rerank

SIG = Signals(words_per_sec=3, audio_energy=None)


def j(start, end, total, text=None):
    return Judged(start=start, end=end, text=text or f"clip {start} {end}", total=total, reply=None, signals=SIG)


def test_dedup_drops_big_overlap_keeps_higher_total():
    low, high = j(0, 30, 0.5), j(10, 40, 0.9)  # overlap 20 s > 50% of 30 s
    assert dedup([low, high]) == [high]


def test_dedup_keeps_small_overlap():
    a, b = j(0, 30, 0.9), j(18, 48, 0.5)  # overlap 12 s = 40% of 30 s
    assert dedup([a, b]) == [a, b]


def test_dedup_drops_near_duplicate_text():
    a = j(0, 30, 0.9, "the best way to learn is to teach someone else")
    b = j(100, 130, 0.5, "The best way to learn, is to teach someone else!")
    assert dedup([a, b]) == [a]


def test_rerank_consistent_winner_moves_up():
    items = [j(0, 30, 0.9), j(40, 70, 0.8), j(80, 110, 0.7, "best")]
    out = rerank(items, lambda a, b: "A" if a.text == "best" else "B" if b.text == "best" else "A", k=3)
    assert out[0].text == "best"


def test_rerank_position_bias_is_a_split():
    items = [j(0, 30, 0.9), j(40, 70, 0.8), j(80, 110, 0.7)]
    assert rerank(items, lambda a, b: "A", k=3) == items


def test_rerank_only_top_k_and_calls_count():
    items = [j(i * 40, i * 40 + 30, 1 - i / 10) for i in range(8)]
    calls = []
    lock = threading.Lock()

    def compare(a, b):
        with lock:
            calls.append((a, b))
        return "B"  # always the second one: a split for every pair

    out = rerank(items, compare, k=6)
    assert len(calls) == 30
    assert all(a in items[:6] and b in items[:6] for a, b in calls)
    assert out == items


def test_rerank_llm_error_is_split():
    items = [j(0, 30, 0.9), j(40, 70, 0.8)]

    def compare(a, b):
        raise LLMError("bad reply")

    assert rerank(items, compare, k=2) == items


def test_rerank_fatal_error_propagates():
    def compare(a, b):
        raise FatalLLMError("no key")

    with pytest.raises(FatalLLMError):
        rerank([j(0, 30, 0.9), j(40, 70, 0.8)], compare, k=2)
