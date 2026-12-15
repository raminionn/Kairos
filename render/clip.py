"""Render one clip as a 1080x1920 mp4 and a jpg thumbnail."""
from __future__ import annotations

from pathlib import Path

from render.ffmpeg import run
from render.models import Clip

WIDTH, HEIGHT = 1080, 1920

# Fill the 9:16 frame, then crop the overflow (center crop). Works for wide
# and for already-tall sources. render/crop.py replaces it with a face-guided crop
# when faces.json is next to clips.json.
VIDEO_FILTER = (
    f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
    f"crop={WIDTH}:{HEIGHT},setsar=1"
)


def render_clip(source: Path, clip: Clip, out_path: Path, video_filter: str | None = None) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{clip.start:.3f}", "-i", str(source), "-t", f"{clip.duration:.3f}",
        "-map", "0:v:0", "-map", "0:a:0?",  # audio optional
        "-vf", video_filter or VIDEO_FILTER,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        str(out_path),
    ])


def make_thumbnail(video: Path, duration: float, out_path: Path) -> None:
    """Grab a frame from the middle of the rendered clip."""
    run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{duration / 2:.3f}", "-i", str(video),
        "-frames:v", "1", "-q:v", "2", str(out_path),
    ])
