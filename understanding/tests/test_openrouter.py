import json

import httpx
import pytest
from pydantic import BaseModel

from understanding import openrouter
from understanding.openrouter import MissingKeyError, OpenRouterError, chat, chat_json


class Answer(BaseModel):
    label: str
    score: float

FAKE_KEY = "test-key-not-real"
MESSAGES = [{"role": "user", "content": "hi"}]


def mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    recorded = []
    monkeypatch.setattr(openrouter, "_sleep", recorded.append)
    return recorded


def replies(*responses):
    """A handler that answers with the given responses in order and counts the calls."""
    queue = list(responses)

    def handler(request):
        handler.calls += 1
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    handler.calls = 0
    return handler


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


def test_network_error_after_all_retries(waits):
    handler = replies(*[httpx.ConnectError("down")] * 3)
    with pytest.raises(OpenRouterError, match="could not reach"):
        chat("some/model", MESSAGES, mock_client(handler))
    assert handler.calls == 3 and waits == [1, 2]


def test_busy_then_ok(waits):
    handler = replies(httpx.Response(429), httpx.Response(503), reply("ok"))
    assert chat("some/model", MESSAGES, mock_client(handler)) == "ok"
    assert handler.calls == 3 and waits == [1, 2]


def test_network_blip_then_ok(waits):
    handler = replies(httpx.ReadTimeout("slow"), reply("ok"))
    assert chat("some/model", MESSAGES, mock_client(handler)) == "ok"
    assert waits == [1]


def test_always_busy_gives_up(waits):
    handler = replies(*[httpx.Response(503)] * 3, reply("would be ok on a 4th try"))
    with pytest.raises(OpenRouterError, match="busy"):
        chat("some/model", MESSAGES, mock_client(handler))
    assert handler.calls == 3  # never a 4th try


@pytest.mark.parametrize("status", [400, 401, 402, 404])
def test_client_errors_are_not_retried(status, waits):
    handler = replies(httpx.Response(status, text="nope"))
    with pytest.raises(OpenRouterError, match=str(status)):
        chat("some/model", MESSAGES, mock_client(handler))
    assert handler.calls == 1 and waits == []


@pytest.mark.parametrize("raw", [
    '{"label": "talk", "score": 0.8}',
    '```json\n{"label": "talk", "score": 0.8}\n```',
    'Sure! {"label": "talk", "score": 0.8} Hope this helps.',
])
def test_chat_json_reads_the_object(raw):
    handler = replies(reply(raw))
    assert chat_json("some/model", MESSAGES, Answer, mock_client(handler)) == Answer(label="talk", score=0.8)
    assert handler.calls == 1


def test_chat_json_asks_again_after_an_invalid_reply():
    handler = replies(reply('{"label": "talk"}'), reply('{"label": "talk", "score": 0.5}'))
    assert chat_json("some/model", MESSAGES, Answer, mock_client(handler)).score == 0.5
    assert handler.calls == 2


def test_chat_json_gives_up_after_two_invalid_replies():
    handler = replies(reply("no json here"), reply('{"label": 1}'))
    with pytest.raises(OpenRouterError, match="not valid Answer JSON"):
        chat_json("some/model", MESSAGES, Answer, mock_client(handler))
    assert handler.calls == 2


@pytest.mark.parametrize("response", [
    httpx.Response(200, text="not json"),
    httpx.Response(200, json={"choices": []}),
    httpx.Response(200, json={"choices": [{"message": {"content": "   "}}]}),
])
def test_bad_reply(response):
    with pytest.raises(OpenRouterError):
        chat("some/model", MESSAGES, mock_client(lambda r: response))
