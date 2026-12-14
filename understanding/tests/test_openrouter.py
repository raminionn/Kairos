import json

import httpx
import pytest

from understanding import openrouter
from understanding.openrouter import MissingKeyError, OpenRouterError, chat

FAKE_KEY = "test-key-not-real"
MESSAGES = [{"role": "user", "content": "hi"}]


def mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)


def test_missing_key(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    with pytest.raises(MissingKeyError):
        chat("some/model", MESSAGES, mock_client(lambda r: reply("x")))


def test_sends_model_messages_and_key():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return reply("  a red car  ")

    assert chat("some/model", MESSAGES, mock_client(handler)) == "a red car"
    assert seen["url"] == openrouter.URL
    assert seen["auth"] == f"Bearer {FAKE_KEY}"
    assert seen["body"]["model"] == "some/model"
    assert seen["body"]["messages"] == MESSAGES


def test_http_error_does_not_leak_the_key():
    client = mock_client(lambda r: httpx.Response(401, text="no auth"))
    with pytest.raises(OpenRouterError) as e:
        chat("some/model", MESSAGES, client)
    assert "401" in str(e.value) and FAKE_KEY not in str(e.value)


def test_network_error():
    def handler(request):
        raise httpx.ConnectError("down")

    with pytest.raises(OpenRouterError, match="could not reach"):
        chat("some/model", MESSAGES, mock_client(handler))


@pytest.mark.parametrize("response", [
    httpx.Response(200, text="not json"),
    httpx.Response(200, json={"choices": []}),
    httpx.Response(200, json={"choices": [{"message": {"content": "   "}}]}),
])
def test_bad_reply(response):
    with pytest.raises(OpenRouterError):
        chat("some/model", MESSAGES, mock_client(lambda r: response))
