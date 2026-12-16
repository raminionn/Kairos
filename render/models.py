"""Clip model and clips.json loader.

Render needs `id`, `start`, `end` and `rank`. `hook_text` is optional and
shown at the top of the reel. Any other field in clips.json is ignored here.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


class ClipsFileError(ValueError):
    """clips.json is missing, unreadable or has an invalid clip."""


@dataclass(frozen=True)
class Clip:
    id: str
    start: float
    end: float
    rank: int
    hook_text: str = ""

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class ClipsFile:
    clips: list[Clip]
    source: str | None  # source video path if clips.json carries one


def _parse_clip(raw: object, index: int) -> Clip:
    if not isinstance(raw, dict):
        raise ClipsFileError(f"clip #{index}: expected an object, got {type(raw).__name__}")

    missing = [k for k in ("id", "start", "end", "rank") if k not in raw]
    if missing:
        raise ClipsFileError(f"clip #{index}: missing field(s) {', '.join(missing)}")

    try:
        start, end = float(raw["start"]), float(raw["end"])
        rank = int(raw["rank"])
    except (TypeError, ValueError) as exc:
        raise ClipsFileError(f"clip #{index}: start/end must be numbers and rank an integer") from exc

    clip_id = str(raw["id"]).strip()
    if not clip_id:
        raise ClipsFileError(f"clip #{index}: id is empty")
    if any(ch in clip_id for ch in "/\\"):
        raise ClipsFileError(f"clip #{index}: id {clip_id!r} must not contain path separators")
    if start < 0:
        raise ClipsFileError(f"clip {clip_id}: start {start} is negative")
    if end <= start:
        raise ClipsFileError(f"clip {clip_id}: end ({end}) must be greater than start ({start})")

    hook = raw.get("hook_text")
    hook_text = " ".join(hook.split()) if isinstance(hook, str) else ""
    return Clip(id=clip_id, start=start, end=end, rank=rank, hook_text=hook_text)


def load_clips(path: str | Path) -> ClipsFile:
    """Read clips.json. Accepts a bare list or {"clips": [...]}."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ClipsFileError(f"clips file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ClipsFileError(f"{path} is not valid JSON: {exc}") from exc

    source = None
    if isinstance(data, dict):
        # ASSUMPTION: the source video path may live under one of these keys.
        # Confirm against contracts/ and trim to the real key.
        for key in ("source", "source_path", "video", "video_path"):
            if isinstance(data.get(key), str):
                source = data[key]
                break
        data = data.get("clips")

    if not isinstance(data, list):
        raise ClipsFileError("clips.json must be a list of clips or an object with a 'clips' list")

    clips = [_parse_clip(raw, i) for i, raw in enumerate(data)]
    ids = [c.id for c in clips]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise ClipsFileError(f"duplicate clip id(s): {', '.join(dupes)}")

    return ClipsFile(clips=clips, source=source)
