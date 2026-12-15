import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from pydantic import BaseModel

from understanding import openrouter
from understanding.openrouter import MissingKeyError, OpenRouterError, Usage, chat, chat_json, reset_usage, usage


class Answer(BaseModel):
    label: str
    score: float

FAKE_KEY = "test-key-not-real"
MESSAGES = [{"role": "user", "content": "hi"}]


def mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def reply(content, prompt_tokens=None, completion_tokens=None):
    body = {"choices": [{"message": {"content": content}}]}
    if prompt_tokens is not None:
        body["usage"] = {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}
    return httpx.Response(200, json=body)


@pytest.fixture(autouse=True)
def fresh_usage():
    reset_usage()
    yield
    reset_usage()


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


def test_usage_counts_calls_and_tokens():
    handler = replies(reply("a", 900, 40), reply("b", 1100, 60))
    client = mock_client(handler)
    chat("some/model", MESSAGES, client)
    chat("some/model", MESSAGES, client)
    assert usage() == Usage(calls=2, prompt_tokens=2000, completion_tokens=100)


def test_usage_counts_every_retry():
    handler = replies(httpx.Response(503), httpx.Response(503), reply("ok", 10, 5))
    chat("some/model", MESSAGES, mock_client(handler))
    assert usage() == Usage(calls=3, prompt_tokens=10, completion_tokens=5)


def test_usage_counts_failed_calls():
    handler = replies(httpx.Response(401, text="no"))
    with pytest.raises(OpenRouterError):
        chat("some/model", MESSAGES, mock_client(handler))
    assert usage() == Usage(calls=1)


def test_reply_without_usage_adds_no_tokens():
    chat("some/model", MESSAGES, mock_client(replies(reply("ok"))))
    assert usage() == Usage(calls=1)


def test_reset_usage():
    chat("some/model", MESSAGES, mock_client(replies(reply("ok", 5, 5))))
    reset_usage()
    assert usage() == Usage()


def test_usage_is_safe_with_parallel_calls():
    client = mock_client(lambda request: reply("ok", 10, 1))
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: chat("some/model", MESSAGES, client), range(40)))
    assert usage() == Usage(calls=40, prompt_tokens=400, completion_tokens=40)


@pytest.mark.parametrize("response", [
    httpx.Response(200, text="not json"),
    httpx.Response(200, json={"choices": []}),
    httpx.Response(200, json={"choices": [{"message": {"content": "   "}}]}),
])
def test_bad_reply(response):
    with pytest.raises(OpenRouterError):
        chat("some/model", MESSAGES, mock_client(lambda r: response))
