from contracts import Segment, Shot, Understanding, Word
from decision.snap import Candidate, boundaries, merge_close, snap


def words(*items):
    return [Word(w=w, start=s, end=e) for w, s, e in items]


def understanding(ws, segments=None, route="transcript", duration=120.0):
    segments = segments or [Segment(start=ws[0].start, end=ws[-1].end, text="x")]
    return Understanding(video_id="t", duration=duration, route=route, speech_ratio=1, asr_confidence=1,
                         words=ws, segments=segments)


def test_period_question_exclaim_and_quotes_end_sentences():
    u = understanding(words(("he", 0, 0.5), ('done."', 0.5, 1), ("why?)", 1.1, 1.5), ("wow!", 1.6, 2),
                            ("and", 2.1, 2.4), ("so", 2.5, 2.8)))
    starts, ends = boundaries(u)
    assert ends == [1, 1.5, 2, 2.8]  # last word always ends a sentence
    assert starts == [0, 1.1, 1.6, 2.1]


def test_long_pause_ends_sentence():
    u = understanding(words(("a", 0, 1), ("b", 1.8, 2), ("c", 2.5, 3)))
    starts, ends = boundaries(u)
    assert ends == [1, 3]  # 0.8 s gap after "a"; 0.5 s gap after "b" is not a pause
    assert starts == [0, 1.8]


# sentences end at 10.0, 30.0, 52.0, 80.0; the next ones start at 10.2, 30.3, 52.4
STARTS = [0.0, 10.2, 30.3, 52.4]
ENDS = [10.0, 30.0, 52.0, 80.0]


def test_snap_moves_start_back_and_end_forward():
    assert snap(Candidate(12, 48, "w"), STARTS, ENDS, 20, 60) == Candidate(10.2, 52.0, "w")


def test_snap_end_falls_back_when_too_long():
    # forward end 80 would give 69.8 s > 60, so it uses the end before 75: 52.0
    assert snap(Candidate(10.2, 75, "w"), STARTS, ENDS, 20, 60) == Candidate(10.2, 52.0, "w")


def test_snap_drops_out_of_range():
    assert snap(Candidate(0, 8, "w"), STARTS, ENDS, 20, 60) is None
    assert snap(Candidate(0, 79, "w"), [0.0], [5.0, 80.0], 20, 60) is None


def test_snap_start_before_first_boundary_uses_first():
    assert snap(Candidate(0, 25, "w"), [3.0, 30.3], ENDS, 20, 60) == Candidate(3.0, 30.0, "w")


def test_vision_route_uses_segment_edges():
    segs = [Segment(start=0, end=12, visual="a"), Segment(start=12, end=40, visual="b")]
    u = Understanding(video_id="t", duration=40, route="vision", speech_ratio=0, asr_confidence=0, segments=segs)
    assert boundaries(u) == ([0, 12], [12, 40])


def test_merge_close_joins_why():
    merged = merge_close([Candidate(10, 40, "a"), Candidate(10.5, 40.8, "b"), Candidate(50, 80, "c")])
    assert merged == [Candidate(10, 40, "a | b"), Candidate(50, 80, "c")]


def test_shots_are_boundaries_when_there_are_no_words():
    u = Understanding(video_id="t", duration=60, route="vision", speech_ratio=0, asr_confidence=0,
                      segments=[Segment(start=0, end=60, visual="a cat")],
                      shots=[Shot(start=0, end=14.2), Shot(start=14.2, end=60)])
    assert boundaries(u) == ([0, 14.2], [14.2, 60])


def test_words_win_over_shots():
    u = understanding(words(("a.", 0, 1), ("b.", 2, 3)))
    u.shots = [Shot(start=0, end=1.5), Shot(start=1.5, end=3)]
    assert boundaries(u) == ([0, 2], [1, 3])
