"""Render every clip; one failing clip never stops the others."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from contracts.faces import Faces
from render.clip import make_thumbnail, render_clip
from render.crop import face_filter
from render.ffmpeg import FFmpegError, probe_duration, require_tools
from render.models import Clip


@dataclass
class ClipResult:
    clip: Clip
    ok: bool
    video: Path | None = None
    thumbnail: Path | None = None
    error: str | None = None


def render_all(clips: list[Clip], source: Path, out_dir: Path, on_result=None,
               faces: Faces | None = None, cuts: list[float] | None = None) -> list[ClipResult]:
    """faces and cuts are optional: without them every clip gets the centre crop."""
    require_tools()
    if not source.is_file():
        raise FFmpegError(f"source video not found: {source}")
    total = probe_duration(source)

    clips_dir = out_dir / "clips"
    results: list[ClipResult] = []
    for clip in sorted(clips, key=lambda c: c.rank):
        result = _render_one(clip, source, clips_dir, total, face_filter(faces, cuts or [], clip.start, clip.end))
        results.append(result)
        if on_result:
            on_result(result)
    return results


def _render_one(clip: Clip, source: Path, clips_dir: Path, total: float, video_filter: str | None = None) -> ClipResult:
    if clip.end > total + 0.05:
        return ClipResult(clip, False, error=f"end {clip.end:.2f}s is past the video length {total:.2f}s")
    video = clips_dir / f"{clip.id}.mp4"
    thumb = clips_dir / f"{clip.id}.jpg"
    try:
        render_clip(source, clip, video, video_filter)
        make_thumbnail(video, clip.duration, thumb)
    except FFmpegError as exc:
        return ClipResult(clip, False, error=str(exc))
    return ClipResult(clip, True, video=video, thumbnail=thumb)
