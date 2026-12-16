"""Render one clip as a 1080x1920 mp4 and a jpg thumbnail."""
from __future__ import annotations

import tempfile
from pathlib import Path

from render.captions import DEFAULT_CAPTION_STYLE, DEFAULT_HOOK_STYLE, Word, build_ass, group_words
from render.ffmpeg import FFmpegError, probe_fps, probe_size, run
from render.models import Clip

WIDTH, HEIGHT = 1080, 1920
DEFAULT_BACKGROUND = Path(__file__).resolve().parent / "assets" / "background.jpg"

CORNER_RADIUS = 48        # pixels; the video card has rounded corners of this size
FILL_TOLERANCE = 0.02     # a video within 2% of 9:16 just fills the frame (no card, no background)

# Fill mode: fill the 9:16 frame and crop the overflow.
FILL_FILTER = (
    f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
    f"crop={WIDTH}:{HEIGHT},setsar=1"
)


def needs_background(src_w: int, src_h: int) -> bool:
    """True when the video is clearly not 9:16, so it goes on the background as a card."""
    return abs((src_w / src_h) / (WIDTH / HEIGHT) - 1) > FILL_TOLERANCE


def fit_size(src_w: int, src_h: int) -> tuple[int, int]:
    """Size of the whole video scaled to fit inside the frame (even numbers)."""
    scale = min(WIDTH / src_w, HEIGHT / src_h)
    even = lambda v, limit: min(limit, max(2, round(v / 2) * 2))  # noqa: E731
    return even(src_w * scale, WIDTH), even(src_h * scale, HEIGHT)


def make_mask(width: int, height: int, radius: int, out: Path) -> None:
    """A white rounded rectangle on black (one frame), used as the card's shape."""
    expr = (f"255*clip({radius}+0.5-hypot(X-clip(X,{radius},W-1-{radius}),"
            f"Y-clip(Y,{radius},H-1-{radius})),0,1)")
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"color=c=white:s={width}x{height}:d=0.04",
         "-vf", f"format=gray,geq=lum='{expr}'", "-frames:v", "1", str(out)])


def background_graph(fw: int, fh: int) -> str:
    return (
        f"[1:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={WIDTH}:{HEIGHT},setsar=1[bg];"
        f"[0:v]scale={fw}:{fh},setsar=1,format=yuva420p[v0];"
        "[2:v]format=gray[m];"
        "[v0][m]alphamerge[fg];"
        "[bg][fg]overlay=x=(W-w)/2:y=(H-h)/2:eof_action=pass,format=yuv420p"
    )


def render_clip(source: Path, clip: Clip, out_path: Path, words: list[Word] | None = None,
                background: Path | None = DEFAULT_BACKGROUND, hook: bool = True,
                caption_style: str = DEFAULT_CAPTION_STYLE, hook_style: str = DEFAULT_HOOK_STYLE) -> bool:
    """Render the clip.

    - A video that is not 9:16 is shown whole as a rounded card on the background image.
    - A video that is (about) 9:16, or background=None, is cropped to fill the frame.
    - `words` (source-video timings) adds burned-in yellow captions.
    - `hook` shows the clip's hook_text at the top for the first few seconds.
    Returns True when captions were added."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    source = Path(source).resolve()
    phrases = group_words(words) if words else []
    has_captions = build_ass(phrases, clip.start, clip.end) is not None
    ass_text = build_ass(phrases, clip.start, clip.end, clip.hook_text if hook else None,
                         caption_style, hook_style)
    captions = ",ass=captions.ass" if ass_text else ""

    use_card = False
    if background is not None:
        background = Path(background)
        if not background.is_file():
            raise FFmpegError(f"background image not found: {background}")
        src_w, src_h = probe_size(source)
        use_card = needs_background(src_w, src_h)

    with tempfile.TemporaryDirectory() as tmp:
        if ass_text:
            # relative name + cwd=tmp avoids Windows drive-letter escaping in filters
            (Path(tmp) / "captions.ass").write_text(ass_text, encoding="utf-8")

        inputs = ["-ss", f"{clip.start:.3f}", "-i", str(source)]
        if use_card:
            fw, fh = fit_size(src_w, src_h)
            mask = Path(tmp) / "mask.png"
            make_mask(fw, fh, min(CORNER_RADIUS, fw // 2, fh // 2), mask)
            fps = probe_fps(source)  # still images loop at the video's frame rate
            inputs += ["-loop", "1", "-framerate", fps, "-i", str(background.resolve()),
                       "-loop", "1", "-framerate", fps, "-i", str(mask)]
            picture = ["-filter_complex", f"{background_graph(fw, fh)}{captions}[out]",
                       "-map", "[out]"]
        else:
            picture = ["-vf", FILL_FILTER + captions, "-map", "0:v:0"]

        run([
            "ffmpeg", "-y", "-v", "error", *inputs,
            "-t", f"{clip.duration:.3f}",
            *picture,
            "-map", "0:a:0?",  # audio optional
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            str(Path(out_path).resolve()),
        ], cwd=tmp)
    return has_captions


def make_thumbnail(video: Path, duration: float, out_path: Path) -> None:
    """Grab a frame from the middle of the rendered clip."""
    run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{duration / 2:.3f}", "-i", str(video),
        "-frames:v", "1", "-q:v", "2", str(out_path),
    ])
