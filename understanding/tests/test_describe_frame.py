import base64
import json

import httpx
import pytest

from understanding import openrouter, vision
from understanding.config import VisionSettings
from understanding.openrouter import OpenRouterError, reset_usage, usage
from understanding.vision import FRAME_MAX_TOKENS, FRAME_PROMPT, Frame, describe_frame

FAKE_JPG = b"\xff\xd8\xff fake jpeg bytes"


@pytest.fixture(autouse=True)
def no_real_calls(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")
    monkeypatch.setattr(openrouter, "_sleep", lambda s: None)
    reset_usage()


@pytest.fixture
def frame(tmp_path):
    path = tmp_path / "0000.jpg"
    path.write_bytes(FAKE_JPG)
    return Frame(time=0.0, path=path)


def client_replying(content, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                         "usage": {"prompt_tokens": 300, "completion_tokens": 20}})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_sends_the_frame_and_prompt_to_the_vision_model(frame):
    seen = []
    describe_frame(frame, VisionSettings(model="some/vision-model"), client_replying("A car.", seen))
    body = seen[0]
    assert body["model"] == "some/vision-model"
    assert body["max_tokens"] == FRAME_MAX_TOKENS
    text, image = body["messages"][0]["content"]
    assert text == {"type": "text", "text": FRAME_PROMPT}
    assert image["image_url"]["url"] == "data:image/jpeg;base64," + base64.b64encode(FAKE_JPG).decode()


@pytest.mark.parametrize("reply,expected", [
    ("A red car drives on a track.", "A red car drives on a track."),
    ('  "A red car drives on a track."  ', "A red car drives on a track."),
    ("\nA red car.\nSecond line the model added.", "A red car."),
])
def test_returns_one_clean_sentence(frame, reply, expected):
    assert describe_frame(frame, client=client_replying(reply)) == expected


def test_counts_the_call(frame):
    describe_frame(frame, client=client_replying("A car."))
    assert (usage().calls, usage().prompt_tokens, usage().completion_tokens) == (1, 300, 20)


def test_api_failure_raises(frame):
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(402, text="no credits")))
    with pytest.raises(OpenRouterError, match="402"):
        describe_frame(frame, client=client)


def test_failed_cache_write_still_returns_the_description(frame, monkeypatch, capsys):
    def broken(key, description):
        raise OSError("disk full")
    monkeypatch.setattr(vision, "save_cached_description", broken)
    description = vision.describe_frame_cached(frame, "0" * 64, VisionSettings(), client_replying("A car."))
    assert description == "A car."
    assert "WARNING   could not save the vision cache" in capsys.readouterr().err
