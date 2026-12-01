"""OpenRouter chat client that returns a validated Pydantic model, with a disk cache."""

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

URL = "https://openrouter.ai/api/v1/chat/completions"
_BACKOFF = [2, 4, 8]  # seconds before try 2, 3, 4
_sleep = time.sleep  # patched in tests

M = TypeVar("M", bound=BaseModel)


class LLMError(Exception):
    pass


class FatalLLMError(LLMError):
    """Retrying cannot help (no key, bad key, no credits). The stage stops."""


def _strict(node):
    """OpenRouter strict mode: every object lists all its properties as required, no extras."""
    if isinstance(node, dict):
        if node.get("type") == "object" and "properties" in node:
            node["additionalProperties"] = False
            node["required"] = list(node["properties"])
        for v in node.values():
            _strict(v)
    elif isinstance(node, list):
        for v in node:
            _strict(v)
    return node


def _post(client: httpx.Client, body: dict, api_key: str) -> str:
    """One reply's content. Retries rate limits, server errors and network errors."""
    for wait in [*_BACKOFF, None]:
        try:
            r = client.post(URL, json=body, headers={"Authorization": f"Bearer {api_key}"}, timeout=120)
        except httpx.HTTPError as e:
            error = f"network error: {type(e).__name__}"
        else:
            if r.status_code in (401, 402, 403):
                raise FatalLLMError(f"OpenRouter refused the request ({r.status_code}): check key and credits")
            if r.status_code == 200:
                try:
                    return r.json()["choices"][0]["message"]["content"]
                except (ValueError, KeyError, IndexError, TypeError) as e:
                    raise LLMError(f"reply has no message content: {type(e).__name__}") from e
            if r.status_code != 429 and r.status_code < 500:
                raise LLMError(f"OpenRouter error {r.status_code}: {r.text[:200]}")
            error = f"OpenRouter busy ({r.status_code})"
        if wait is None:
            raise LLMError(error)
        _sleep(wait)
    raise AssertionError("unreachable")


def complete_json(
    model: str,
    messages: list[dict],
    schema: Type[M],
    cache_dir: Path,
    client: httpx.Client | None = None,
) -> M:
    """Ask `model` for a reply that matches `schema`. Invalid replies get one more try."""
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise FatalLLMError("OPENROUTER_API_KEY is not set")

    json_schema = _strict(schema.model_json_schema())
    key = hashlib.sha256(json.dumps([model, messages, json_schema], sort_keys=True).encode()).hexdigest()
    cached = Path(cache_dir) / f"{key}.json"
    if cached.exists():
        try:
            return schema.model_validate_json(cached.read_text(encoding="utf-8"))
        except ValidationError:
            pass  # damaged file (crash mid-write): ask again and overwrite it

    body = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": schema.__name__, "strict": True, "schema": json_schema},
        },
    }
    client = client or httpx.Client()
    error = None
    for _ in range(2):
        content = _post(client, body, api_key)
        try:
            result = schema.model_validate_json(content)
        except ValidationError as e:
            error = e
            continue
        cached.parent.mkdir(parents=True, exist_ok=True)
        tmp = cached.with_name(f"{cached.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, cached)  # atomic: a crash never leaves half a file
        return result
    raise LLMError(f"reply does not match {schema.__name__}: {error.error_count()} errors")
