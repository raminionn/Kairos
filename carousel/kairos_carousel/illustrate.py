"""Optional AI picture for the problem slide: one flat illustration of the reader's problem.

The only network call in kairos_carousel, and only when the brief asks for it ("illustrate": true).
Any failure returns None and the slide is built without a picture. Pictures are cached by prompt.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "data" / "cache" / "carousel"
URL = "https://openrouter.ai/api/v1/images"
MODEL = os.environ.get("KAIROS_CAROUSEL_IMAGE_MODEL", "google/gemini-nano-banana-3")


def prompt_for(problem: str, primary: str) -> str:
    return (f'Flat vector editorial illustration that shows this problem: "{problem}". '
            "One clear scene with one person, easy to understand at a glance. "
            f"Style: modern flat illustration, simple shapes, soft shadows, limited palette of {primary}, "
            "a light tint of it, charcoal and one warm accent. Plain pure white background, no border, no text, "
            "no letters, no logos, no watermark. Centered, generous empty space around the scene.")


def _key() -> str | None:
    if not os.environ.get("OPENROUTER_API_KEY"):
        try:
            from dotenv import load_dotenv
            load_dotenv(REPO / ".env")
        except ImportError:
            pass
    return os.environ.get("OPENROUTER_API_KEY")


def problem_illustration(problem: str, primary: str) -> str | None:
    """PNG data URI of an illustration of the problem, or None (no key, network error, no image)."""
    prompt = prompt_for(problem, primary)
    cached = CACHE / (hashlib.sha256(f"{MODEL}\n{prompt}".encode()).hexdigest()[:32] + ".png")
    if cached.exists():
        return "data:image/png;base64," + base64.b64encode(cached.read_bytes()).decode()
    key = _key()
    if not key:
        print("WARNING   no OPENROUTER_API_KEY: problem slide made without a picture", file=sys.stderr)
        return None
    body = json.dumps({"model": MODEL, "prompt": prompt, "n": 1, "aspect_ratio": "4:3"}).encode()
    req = urllib.request.Request(URL, body, {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            data = json.load(r)["data"][0]
        raw = base64.b64decode(data.get("b64_json") or data["url"].split(",", 1)[1])
    except Exception as e:  # network, HTTP error, no image in the reply
        print(f"WARNING   problem picture failed, slide made without it: {type(e).__name__}: {e}", file=sys.stderr)
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(raw)
    return "data:image/png;base64," + base64.b64encode(raw).decode()
