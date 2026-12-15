"""Small OpenRouter chat client for the understanding layer (vision path and genre classifier).

The key is read only from OPENROUTER_API_KEY (loaded from .env by understanding.config).
It is never printed, logged or written to a file.
"""

import os
import threading
import time
from dataclasses import dataclass, replace
from typing import Any, Dict, List, Optional, Type, TypeVar

import httpx
from pydantic import BaseModel

from understanding.config import OPENROUTER_KEY_ENV  # importing config also loads .env

URL = "https://openrouter.ai/api/v1/chat/completions"
TIMEOUT_S = 60.0
RETRY_STATUS = {429, 500, 502, 503, 504}  # busy or temporary server trouble
BACKOFF_S = (1, 2)  # at most 2 retries: wait 1 s before try 2 and 2 s before try 3, then give up
_sleep = time.sleep  # replaced in tests so they never wait

Message = Dict[str, Any]
M = TypeVar("M", bound=BaseModel)


@dataclass
class Usage:
    calls: int = 0  # every request sent, retries and failures included
    prompt_tokens: int = 0
    completion_tokens: int = 0


_usage = Usage()
_usage_lock = threading.Lock()  # frames are described in parallel later


def usage() -> Usage:
    """A copy of the counts since the last reset_usage()."""
    with _usage_lock:
        return replace(_usage)


def reset_usage() -> None:
    with _usage_lock:
        _usage.calls = _usage.prompt_tokens = _usage.completion_tokens = 0


def count_call() -> None:
    with _usage_lock:
        _usage.calls += 1


def count_tokens(response: httpx.Response) -> None:
    """Add the token counts OpenRouter reports in the reply; a reply without them adds nothing."""
    try:
        reported = response.json().get("usage") or {}
        prompt, completion = int(reported.get("prompt_tokens", 0)), int(reported.get("completion_tokens", 0))
    except (ValueError, AttributeError, TypeError):
        return
    with _usage_lock:
        _usage.prompt_tokens += prompt
        _usage.completion_tokens += completion


class OpenRouterError(Exception):
    pass


class MissingKeyError(OpenRouterError):
    pass


def api_key() -> str:
    key = os.environ.get(OPENROUTER_KEY_ENV)
    if not key:
        raise MissingKeyError(f"{OPENROUTER_KEY_ENV} is not set; add it to .env")
    return key


def chat(
    model: str,
    messages: List[Message],
    client: Optional[httpx.Client] = None,
    max_tokens: Optional[int] = None,
) -> str:
    """Send one chat request and return the reply text. max_tokens caps the length (and cost) of the reply."""
    headers = {"Authorization": f"Bearer {api_key()}", "X-Title": "Kairos"}
    body: Dict[str, Any] = {"model": model, "messages": messages, "temperature": 0}
    if max_tokens is not None:
        body["max_tokens"] = max_tokens
    http = client or httpx.Client(timeout=TIMEOUT_S)
    try:
        response = post_with_retries(http, headers, body)
    finally:
        if client is None:
            http.close()
    if response.status_code != 200:
        raise OpenRouterError(f"OpenRouter error {response.status_code}: {response.text[:200]}")
    count_tokens(response)
    return reply_text(response)


def chat_json(model: str, messages: List[Message], schema: Type[M], client: Optional[httpx.Client] = None) -> M:
    """Like chat, but the reply must be JSON matching `schema`. An invalid reply gets one more try."""
    problem = ""
    for _ in range(2):
        try:
            return parse_json(chat(model, messages, client), schema)
        except ValueError as e:  # pydantic's ValidationError is a ValueError too
            problem = str(e).splitlines()[0]
    raise OpenRouterError(f"reply is not valid {schema.__name__} JSON: {problem}")


def parse_json(raw: str, schema: Type[M]) -> M:
    """Read the JSON object in a reply, ignoring code fences or text around it."""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end < start:
        raise ValueError("no JSON object in the reply")
    return schema.model_validate_json(raw[start : end + 1])


def post_with_retries(http: httpx.Client, headers: Dict[str, str], body: Dict[str, Any]) -> httpx.Response:
    """Retry only when OpenRouter is busy or unreachable; other errors are returned at once."""
    for wait in (*BACKOFF_S, None):
        try:
            count_call()
            response = http.post(URL, headers=headers, json=body)
            if response.status_code not in RETRY_STATUS:
                return response
            error = f"OpenRouter busy ({response.status_code})"
        except httpx.HTTPError as e:
            error = f"could not reach OpenRouter: {type(e).__name__}"
        if wait is None:
            raise OpenRouterError(f"{error}, gave up after {len(BACKOFF_S) + 1} tries")
        _sleep(wait)
    raise AssertionError("unreachable")


def reply_text(response: httpx.Response) -> str:
    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise OpenRouterError("OpenRouter reply has no message content") from None
    if not isinstance(content, str) or not content.strip():
        raise OpenRouterError("OpenRouter reply is empty")
    return content.strip()
