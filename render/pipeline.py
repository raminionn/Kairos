"""Render every clip; one failing clip never stops the others."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from render.clip import DEFAULT_BACKGROUND, make_thumbnail, render_clip
from render.ffmpeg import FFmpegError, probe_duration, require_tools
from render.captions import DEFAULT_CAPTION_STYLE, DEFAULT_HOOK_STYLE, Word
from render.models import Clip


@dataclass
class ClipResult:
    clip: Clip
    ok: bool
    video: Path | None = None
    thumbnail: Path | None = None
    error: str | None = None
    captions: bool = False
    hook: bool = False


def render_all(clips: list[Clip], source: Path, out_dir: Path, on_result=None,
               words: list[Word] | None = None,
               background: Path | None = DEFAULT_BACKGROUND, hook: bool = True,
               caption_style: str = DEFAULT_CAPTION_STYLE,
               hook_style: str = DEFAULT_HOOK_STYLE) -> list[ClipResult]:
    require_tools()
    if background is not None and not Path(background).is_file():
        raise FFmpegError(f"background image not found: {background}")
    if not source.is_file():
        raise FFmpegError(f"source video not found: {source}")
    total = probe_duration(source)

    clips_dir = out_dir / "clips"
    results: list[ClipResult] = []
    for clip in sorted(clips, key=lambda c: c.rank):
        result = _render_one(clip, source, clips_dir, total, words, background, hook,
                             caption_style, hook_style)
        results.append(result)
        if on_result:
            on_result(result)
    return results


def _render_one(clip: Clip, source: Path, clips_dir: Path, total: float,
                words: list[Word] | None = None, background: Path | None = None,
                hook: bool = True, caption_style: str = DEFAULT_CAPTION_STYLE,
                hook_style: str = DEFAULT_HOOK_STYLE) -> ClipResult:
    if clip.end > total + 0.05:
        return ClipResult(clip, False, error=f"end {clip.end:.2f}s is past the video length {total:.2f}s")
    video = clips_dir / f"{clip.id}.mp4"
    thumb = clips_dir / f"{clip.id}.jpg"
    try:
        captioned = render_clip(source, clip, video, words, background, hook,
                                caption_style, hook_style)
        make_thumbnail(video, clip.duration, thumb)
    except FFmpegError as exc:
        return ClipResult(clip, False, error=str(exc))
    return ClipResult(clip, True, video=video, thumbnail=thumb, captions=captioned,
                      hook=hook and bool(clip.hook_text))
