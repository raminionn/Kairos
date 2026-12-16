"""Safety net for the eval tests: no real API calls and no writes into the real data/cache folders."""

import httpx
import pytest

from understanding import genre, openrouter, vision


def _no_network(self, request):
    raise AssertionError(f"a test tried to reach the real network: {request.url}")


@pytest.fixture(autouse=True)
def no_real_api_calls(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _no_network)
    monkeypatch.setattr(vision, "CACHE_DIR", tmp_path / "cache" / "vision")
    monkeypatch.setattr(genre, "CACHE_DIR", tmp_path / "cache" / "genre")
    monkeypatch.setattr(openrouter, "_sleep", lambda s: None)
    openrouter.reset_usage()
