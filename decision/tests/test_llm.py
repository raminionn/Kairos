import json

import httpx
import pytest
from pydantic import BaseModel

from decision import llm
from decision.llm import FatalLLMError, LLMError, complete_json

MESSAGES = [{"role": "user", "content": "hi"}]


class Reply(BaseModel):
    answer: str


def ok(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def client_for(responses, seen=None):
    """httpx client that returns `responses` in order and records each request body."""
    queue = list(responses)

    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(json.loads(request.content))
        return queue.pop(0)

    return httpx.Client(transport=httpx.MockTransport(handle))


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    sleeps = []
    monkeypatch.setattr(llm, "_sleep", sleeps.append)
    return sleeps


def test_returns_parsed_model_and_caches(tmp_path):
    seen = []
    client = client_for([ok('{"answer": "x"}')], seen)
    first = complete_json("m", MESSAGES, Reply, tmp_path, client)
    second = complete_json("m", MESSAGES, Reply, tmp_path, client)
    assert first.answer == second.answer == "x"
    assert len(seen) == 1


def test_missing_key_is_fatal(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    with pytest.raises(FatalLLMError):
        complete_json("m", MESSAGES, Reply, tmp_path, client_for([]))


def test_402_is_fatal(tmp_path):
    seen = []
    with pytest.raises(FatalLLMError):
        complete_json("m", MESSAGES, Reply, tmp_path, client_for([httpx.Response(402)], seen))
    assert len(seen) == 1


def test_429_retries_then_succeeds(tmp_path, env):
    client = client_for([httpx.Response(429), ok('{"answer": "y"}')])
    assert complete_json("m", MESSAGES, Reply, tmp_path, client).answer == "y"
    assert env == [2]


def test_bad_json_retried_once_then_error(tmp_path):
    seen = []
    client = client_for([ok("not json"), ok('{"wrong": 1}')], seen)
    with pytest.raises(LLMError):
        complete_json("m", MESSAGES, Reply, tmp_path, client)
    assert len(seen) == 2
    assert not list(tmp_path.iterdir())  # bad replies are not cached


def test_request_has_temperature_0_and_strict_schema(tmp_path):
    seen = []
    complete_json("m", MESSAGES, Reply, tmp_path, client_for([ok('{"answer": "x"}')], seen))
    body = seen[0]
    assert body["temperature"] == 0
    assert body["model"] == "m"
    fmt = body["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["strict"] is True
    assert fmt["json_schema"]["schema"]["required"] == ["answer"]
    assert fmt["json_schema"]["schema"]["additionalProperties"] is False


def test_corrupt_cache_file_is_a_miss(tmp_path):
    seen = []
    complete_json("m", MESSAGES, Reply, tmp_path, client_for([ok('{"answer": "x"}')], seen))
    (cache_file,) = tmp_path.iterdir()
    cache_file.write_text('{"answ', encoding="utf-8")  # truncated by a crash mid-write
    client = client_for([ok('{"answer": "y"}')], seen)
    assert complete_json("m", MESSAGES, Reply, tmp_path, client).answer == "y"
    assert len(seen) == 2


def test_schema_change_is_a_cache_miss(tmp_path):
    seen = []
    complete_json("m", MESSAGES, Reply, tmp_path, client_for([ok('{"answer": "x"}')], seen))

    class Reply2(BaseModel):  # same name, new field
        answer: str
        extra: int

    Reply2.__name__ = "Reply"
    client = client_for([ok('{"answer": "x", "extra": 1}')], seen)
    assert complete_json("m", MESSAGES, Reply2, tmp_path, client).extra == 1
    assert len(seen) == 2
