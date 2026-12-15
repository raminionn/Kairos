import pytest

import contracts.genres as genres
from understanding.genre import GenreResult, parse_response


@pytest.mark.parametrize("raw,expected", [
    ('{"genre": "gaming", "confidence": 0.92}', GenreResult("gaming", 0.92)),
    ('```json\n{"genre": "talk", "confidence": 0.7}\n```', GenreResult("talk", 0.7)),
    ('{"genre": " Cooking ", "confidence": 1}', GenreResult("cooking", 1.0)),
    ('{"genre": "vlog", "confidence": 0.61234, "reason": "travel footage"}', GenreResult("vlog", 0.612)),
])
def test_valid_replies(raw, expected):
    assert parse_response(raw) == expected


@pytest.mark.parametrize("raw", [
    '{"genre": "interview", "confidence": 0.9}',  # not in contracts/genres.py
    '{"genre": "gaming", "confidence": 1.5}',
    '{"genre": "gaming", "confidence": -0.1}',
    '{"genre": "gaming"}',
    '{"confidence": 0.9}',
    "gaming, pretty sure",
    "",
])
def test_invalid_replies_raise_value_error(raw):
    with pytest.raises(ValueError):
        parse_response(raw)


def test_genre_added_in_contracts_is_accepted(monkeypatch):
    monkeypatch.setattr(genres, "GENRES", genres.GENRES + ("podcast",))
    assert parse_response('{"genre": "podcast", "confidence": 0.8}').genre == "podcast"
