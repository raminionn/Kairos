"""Render one clip as a 1080x1920 mp4 and a jpg thumbnail."""
from __future__ import annotations

import tempfile
from pathlib import Path

from render.captions import Word, build_ass, group_words
from render.ffmpeg import run
from render.models import Clip

WIDTH, HEIGHT = 1080, 1920

# Fill the 9:16 frame, then crop the overflow (center crop). Works for wide
# and for already-tall sources. Smarter cropping with `shots` can replace this.
VIDEO_FILTER = (
    f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
    f"crop={WIDTH}:{HEIGHT},setsar=1"
)


def render_clip(source: Path, clip: Clip, out_path: Path, words: list[Word] | None = None) -> bool:
    """Render the clip. If `words` (source-video timings) are given, burn in
    yellow captions. Returns True when captions were added."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ass_text = build_ass(group_words(words), clip.start, clip.end) if words else None

    with tempfile.TemporaryDirectory() as tmp:
        vf = VIDEO_FILTER
        if ass_text:
            (Path(tmp) / "captions.ass").write_text(ass_text, encoding="utf-8")
            # relative name + cwd=tmp avoids Windows drive-letter escaping in filters
            vf += ",ass=captions.ass"
        run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{clip.start:.3f}", "-i", str(Path(source).resolve()), "-t", f"{clip.duration:.3f}",
            "-map", "0:v:0", "-map", "0:a:0?",  # audio optional
            "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            str(Path(out_path).resolve()),
        ], cwd=tmp)
    return ass_text is not None


def make_thumbnail(video: Path, duration: float, out_path: Path) -> None:
    """Grab a frame from the middle of the rendered clip."""
    run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{duration / 2:.3f}", "-i", str(video),
        "-frames:v", "1", "-q:v", "2", str(out_path),
    ])
