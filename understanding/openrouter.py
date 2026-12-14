"""Small OpenRouter chat client for the understanding layer (vision path and genre classifier).

The key is read only from OPENROUTER_API_KEY (loaded from .env by understanding.config).
It is never printed, logged or written to a file.
"""

import os
from typing import Any, Dict, List, Optional

import httpx

from understanding.config import OPENROUTER_KEY_ENV  # importing config also loads .env

URL = "https://openrouter.ai/api/v1/chat/completions"
TIMEOUT_S = 60.0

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
        response = http.post(URL, headers=headers, json=body)
    except httpx.HTTPError as e:
        raise OpenRouterError(f"could not reach OpenRouter: {type(e).__name__}") from None
    finally:
        if client is None:
            http.close()
    if response.status_code != 200:
        raise OpenRouterError(f"OpenRouter error {response.status_code}: {response.text[:200]}")
    return reply_text(response)


def reply_text(response: httpx.Response) -> str:
    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise OpenRouterError("OpenRouter reply has no message content") from None
    if not isinstance(content, str) or not content.strip():
        raise OpenRouterError("OpenRouter reply is empty")
    return content.strip()
