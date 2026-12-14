"""Small OpenRouter chat client for the understanding layer (vision path and genre classifier).

The key is read only from OPENROUTER_API_KEY (loaded from .env by understanding.config).
It is never printed, logged or written to a file.
"""

import os
import time
from typing import Any, Dict, List, Optional

import httpx

from understanding.config import OPENROUTER_KEY_ENV  # importing config also loads .env

URL = "https://openrouter.ai/api/v1/chat/completions"
TIMEOUT_S = 60.0
RETRY_STATUS = {429, 500, 502, 503, 504}  # busy or temporary server trouble
BACKOFF_S = (2, 4, 8)  # seconds to wait before try 2, 3 and 4
_sleep = time.sleep  # replaced in tests so they never wait

Message = Dict[str, Any]


class OpenRouterError(Exception):
    pass


class MissingKeyError(OpenRouterError):
    pass


def api_key() -> str:
    key = os.environ.get(OPENROUTER_KEY_ENV)
    if not key:
        raise MissingKeyError(f"{OPENROUTER_KEY_ENV} is not set; add it to .env")
    return key


def chat(model: str, messages: List[Message], client: Optional[httpx.Client] = None) -> str:
    """Send one chat request and return the reply text."""
    headers = {"Authorization": f"Bearer {api_key()}", "X-Title": "Kairos"}
    body = {"model": model, "messages": messages, "temperature": 0}
    http = client or httpx.Client(timeout=TIMEOUT_S)
    try:
        response = post_with_retries(http, headers, body)
    finally:
        if client is None:
            http.close()
    if response.status_code != 200:
        raise OpenRouterError(f"OpenRouter error {response.status_code}: {response.text[:200]}")
    return reply_text(response)


def post_with_retries(http: httpx.Client, headers: Dict[str, str], body: Dict[str, Any]) -> httpx.Response:
    """Retry only when OpenRouter is busy or unreachable; other errors are returned at once."""
    for wait in (*BACKOFF_S, None):
        try:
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
