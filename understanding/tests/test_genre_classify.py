import json

import httpx
import pytest

from contracts import Segment
from understanding import genre, openrouter
from understanding.config import GenreSettings
from understanding.genre import GENRE_MAX_TOKENS, GenreResult, classify_genre
from understanding.openrouter import reset_usage, usage

SEGMENTS = [Segment(start=0.0, end=28.0, visual="A red car in a Rocket League match.")]


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")
    monkeypatch.setattr(openrouter, "_sleep", lambda s: None)
    reset_usage()


def client(content=None, status=200, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        if status != 200:
            return httpx.Response(status, text="nope")
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_classifies_with_one_call(capsys):
    seen = []
    result = classify_genre(SEGMENTS, 140.0, GenreSettings(model="some/text-model"),
                            client('{"genre": "gaming", "confidence": 0.95}', seen=seen))
    assert result == GenreResult("gaming", 0.95) and not result.is_stub
    assert seen[0]["model"] == "some/text-model" and seen[0]["max_tokens"] == GENRE_MAX_TOKENS
    assert "Rocket League" in seen[0]["messages"][0]["content"]
    assert usage().calls == 1 and capsys.readouterr().err == ""


@pytest.mark.parametrize("make_client", [
    lambda: client(status=402),                                         # no credits
    lambda: client('{"genre": "interview", "confidence": 0.9}'),       # genre not in the contract
    lambda: client("I think it is a gaming video."),                    # no JSON
])
def test_failure_falls_back_to_unknown_with_a_warning(make_client, capsys):
    result = classify_genre(SEGMENTS, 140.0, client=make_client())
    assert result == GenreResult("unknown", 0.0)
    assert "WARNING   genre classifier failed, using 'unknown'" in capsys.readouterr().err


def test_missing_key_falls_back(monkeypatch, capsys):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert classify_genre(SEGMENTS, 140.0).genre == "unknown"
    assert "OPENROUTER_API_KEY" in capsys.readouterr().err
    assert usage().calls == 0


def test_no_segments_makes_no_call(capsys):
    assert classify_genre([], 30.0, client=client(status=500)).genre == "unknown"
    assert usage().calls == 0
    assert "no API call made" in capsys.readouterr().err


def test_bad_reply_is_not_asked_again():
    classify_genre(SEGMENTS, 140.0, client=client("not json"))
    assert usage().calls == 1


GAMING = '{"genre": "gaming", "confidence": 0.95}'


def test_second_call_uses_the_cache():
    first = classify_genre(SEGMENTS, 140.0, client=client(GAMING))
    second = classify_genre(SEGMENTS, 140.0, client=client(status=500))  # would fail if it called the API
    assert first == second == GenreResult("gaming", 0.95)
    assert usage().calls == 1


def test_other_content_or_model_is_not_reused():
    classify_genre(SEGMENTS, 140.0, client=client(GAMING))
    other = [Segment(start=0.0, end=10.0, text="Today we cook pasta.")]
    classify_genre(other, 140.0, client=client('{"genre": "cooking", "confidence": 0.9}'))
    classify_genre(SEGMENTS, 140.0, GenreSettings(model="other/model"), client(GAMING))
    assert usage().calls == 3


def test_fallback_is_not_cached():
    assert classify_genre(SEGMENTS, 140.0, client=client(status=402)).genre == "unknown"
    assert classify_genre(SEGMENTS, 140.0, client=client(GAMING)).genre == "gaming"


def test_damaged_or_outdated_cache_is_asked_again(monkeypatch):
    from understanding import genre
    classify_genre(SEGMENTS, 140.0, client=client(GAMING))
    for path in genre.CACHE_DIR.glob("*.json"):
        path.write_text('{"genre": "removed-genre", "confidence": 0.9}')
    assert classify_genre(SEGMENTS, 140.0, client=client(GAMING)).genre == "gaming"
    assert usage().calls == 2


def test_estimate_cost():
    from understanding.genre import estimate_cost
    settings = GenreSettings(price_in_per_mtok=0.10, price_out_per_mtok=0.40, est_tokens_in=1200, est_tokens_out=20)
    assert estimate_cost(settings) == pytest.approx(0.000128)


def test_failed_cache_write_still_returns_the_result(monkeypatch, capsys):
    def broken(key, result):
        raise OSError("disk full")
    monkeypatch.setattr(genre, "save_cached_genre", broken)
    result = classify_genre(SEGMENTS, 140.0, client=client('{"genre": "gaming", "confidence": 0.9}'))
    assert result == GenreResult("gaming", 0.9)
    assert "WARNING   could not save the genre cache" in capsys.readouterr().err
