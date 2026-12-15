import contracts.genres as genres
from contracts import GENRES, Segment
from understanding.config import GenreSettings
from understanding.genre import build_prompt, pick_lines

SEGMENTS = [
    Segment(start=0.0, end=4.0, text="Welcome back to the show."),
    Segment(start=4.0, end=9.0, text="Today we talk about editing.", visual="two people at a desk"),
    Segment(start=9.0, end=15.0, visual="a red car on a field"),
]


def test_offers_every_contract_genre_except_unknown():
    prompt = build_prompt(SEGMENTS, 15.0)
    for genre in GENRES:
        assert (f"- {genre}" in prompt) == (genre != "unknown")


def test_genre_added_in_contracts_is_offered(monkeypatch):
    monkeypatch.setattr(genres, "GENRES", GENRES + ("podcast",))
    assert "- podcast" in build_prompt(SEGMENTS, 15.0)


def test_includes_text_screen_and_times():
    prompt = build_prompt(SEGMENTS, 15.0)
    assert "[0s] Welcome back to the show." in prompt
    assert "[4s] Today we talk about editing. (screen: two people at a desk)" in prompt
    assert "[9s] (screen: a red car on a field)" in prompt
    assert "Video length: 15 seconds" in prompt
    assert '{"genre":' in prompt and '"confidence"' in prompt


def test_no_segments():
    assert "(no transcript or screen description)" in build_prompt([], 30.0)


def test_long_video_is_cut_to_the_budget_but_covers_start_and_end():
    many = [Segment(start=float(i), end=i + 1.0, text=f"sentence number {i} " + "x" * 40) for i in range(500)]
    prompt = build_prompt(many, 500.0, settings=GenreSettings(max_prompt_chars=2000))
    body = prompt.split("start times:\n", 1)[1].split("\n\nReply", 1)[0]
    assert len(body) <= 2000
    assert "sentence number 0 " in body and "sentence number 499 " in body


def test_pick_lines_keeps_everything_that_fits():
    assert pick_lines(["a", "b", "c"], 100) == ["a", "b", "c"]


def fits(lines, budget):
    return sum(len(line) + 1 for line in lines) <= budget


def test_a_single_line_over_the_budget_is_cut_to_fit():
    picked = pick_lines(["[0s] " + "x" * 5000], 100)
    assert picked and picked[0].startswith("[0s] xxx")
    assert fits(picked, 100)


def test_one_long_line_does_not_drop_the_rest():
    lines = ["[0s] welcome back", "[5s] " + "y" * 5000, "[9s] see you next time"]
    picked = pick_lines(lines, 100)
    assert "[0s] welcome back" in picked and "[9s] see you next time" in picked
    assert fits(picked, 100)


def test_prompt_is_never_empty_when_there_is_text():
    long_segment = [Segment(start=0.0, end=60.0, text="a very long monologue " * 400)]
    prompt = build_prompt(long_segment, 60.0, settings=GenreSettings(max_prompt_chars=500))
    body = prompt.split("start times:\n", 1)[1].split("\n\nReply", 1)[0]
    assert body.startswith("[0s] a very long monologue")
    assert len(body) <= 500
