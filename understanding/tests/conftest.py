"""Safety net for every test in understanding/tests: no real API calls, ever, and no writes
into the real data/cache or data/models folders.

The real key in .env is removed for each test, and real network traffic is blocked.
Tests that need a key set a fake one; fake connections (httpx.MockTransport) keep working.
"""

import httpx
import pytest

from understanding import config, genre, vision


def _no_network(self, request):
    raise AssertionError(f"a test tried to reach the real network: {request.url}")


@pytest.fixture(autouse=True)
def no_real_api_calls(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _no_network)
    monkeypatch.setattr(vision, "CACHE_DIR", tmp_path / "cache" / "vision")
    monkeypatch.setattr(genre, "CACHE_DIR", tmp_path / "cache" / "genre")
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "models")
