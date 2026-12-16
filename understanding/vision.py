"""Vision path: sample frames from the video and describe them with a hosted VLM through OpenRouter.

Every failure (missing key, no frames, FFmpeg or API error) is raised as VisionError, so run.py
can apply its fallback rules. After the first failed frame no new frames are sent.
"""

import base64
import hashlib
import json
import os
import subprocess
import sys
import threading
from contextlib import suppress
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

import httpx

from contracts import MediaInfo, Segment
from understanding.config import REPO_ROOT, VISION, VISION_CACHE_DIR, WORK_DIR, VisionSettings
from understanding.ingest import require_tool
from understanding.openrouter import TIMEOUT_S, Message, OpenRouterError, api_key, chat

FRAME_PROMPT = (
    "This is one frame from a video. In one short sentence (at most 25 words), describe what is on "
    "screen: people, actions, objects, setting and any readable on-screen text. "
    "Reply with the sentence only."
)
FRAME_MAX_TOKENS = 80  # one sentence; also caps the cost of a runaway reply
CACHE_DIR = VISION_CACHE_DIR  # replaced in tests


class VisionError(Exception):
    """The vision path could not describe the video (no frames, API failure, missing key)."""


@dataclass(frozen=True)
class Frame:
    time: float  # seconds from the start of the video
    path: Path  # extracted image file


@dataclass(frozen=True)
class VisionResult:
    segments: List[Segment] = field(default_factory=list)  # text=None, visual=description
    is_stub: bool = False


def frame_times(duration: float, interval: float, max_frames: int) -> List[float]:
    """One time every `interval` seconds; if that gives too many, spread max_frames evenly instead."""
    if duration <= 0 or max_frames <= 0:
        return []
    count = int(duration // interval) + (1 if duration % interval else 0)
    if count > max_frames:
        interval, count = duration / max_frames, max_frames
    return [round(i * interval, 3) for i in range(count)]


def extract_frame(src: Path, time: float, dst: Path, max_width: int) -> bool:
    """Save the frame at `time` as a jpg no wider than max_width. FFmpeg applies the video's
    rotation itself (autorotate), so portrait phone videos come out upright."""
    cmd = [require_tool("ffmpeg"), "-y", "-v", "error", "-ss", f"{time:.3f}", "-i", str(src),
           "-frames:v", "1", "-vf", f"scale='min({max_width},iw)':-2", "-q:v", "3", str(dst)]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return dst.is_file()


def sample_frames(media: MediaInfo, settings: VisionSettings = VISION, out_dir: Optional[Path] = None) -> List[Frame]:
    """Extract frames into data/work/<video_id>/frames/ (or out_dir). A time with no frame
    (for example at the very end) is skipped."""
    src = REPO_ROOT / media.source_path
    folder = Path(out_dir or WORK_DIR / media.video_id / "frames")
    folder.mkdir(parents=True, exist_ok=True)
    frames = []
    for i, t in enumerate(frame_times(media.duration, settings.frame_interval_s, settings.max_frames)):
        dst = folder / f"{i:04d}.jpg"
        if extract_frame(src, t, dst, settings.max_width):
            frames.append(Frame(time=t, path=dst))
    return frames


def frame_messages(frame: Frame) -> List[Message]:
    image = base64.b64encode(frame.path.read_bytes()).decode("ascii")
    return [{
        "role": "user",
        "content": [
            {"type": "text", "text": FRAME_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image}"}},
        ],
    }]


def clean_sentence(reply: str) -> str:
    """First non-empty line of the reply, without surrounding quotes."""
    line = next(line for line in reply.splitlines() if line.strip())
    return line.strip().strip('"').strip()


def describe_frame(frame: Frame, settings: VisionSettings = VISION, client: Optional[httpx.Client] = None) -> str:
    """Send one frame to settings.model through OpenRouter and return one sentence about what is on screen.
    Raises OpenRouterError if the call fails."""
    reply = chat(settings.model, frame_messages(frame), client, max_tokens=FRAME_MAX_TOKENS)
    return clean_sentence(reply)


def frames_to_segments(frames: List[Frame], descriptions: List[str], duration: float) -> List[Segment]:
    """Each description covers from its frame's time until the next frame (the last one until the end)."""
    ends = [f.time for f in frames[1:]] + [duration]
    return [
        Segment(start=f.time, end=end, text=None, visual=d)
        for f, end, d in zip(frames, ends, descriptions)
        if end > f.time
    ]


def estimate_cost(duration: float, settings: VisionSettings = VISION) -> Tuple[int, float]:
    """Number of frames the vision path would send, and the estimated dollars, without any API call."""
    frames = len(frame_times(duration, settings.frame_interval_s, settings.max_frames))
    dollars = frames * (settings.est_tokens_in_per_frame * settings.price_in_per_mtok
                        + settings.est_tokens_out_per_frame * settings.price_out_per_mtok) / 1_000_000
    return frames, dollars


def frame_cache_key(video_sha256: str, time: float, settings: VisionSettings) -> str:
    """Same video, same frame time, same model, prompt and frame size: same description."""
    parts = {"video_sha256": video_sha256, "time": time, "model": settings.model,
             "prompt": FRAME_PROMPT, "max_tokens": FRAME_MAX_TOKENS, "max_width": settings.max_width}
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def load_cached_description(key: str) -> Optional[str]:
    try:
        description = json.loads((CACHE_DIR / f"{key}.json").read_text(encoding="utf-8"))["description"]
    except (OSError, ValueError, KeyError, TypeError):
        return None  # missing or damaged: describe the frame again
    return description if isinstance(description, str) and description else None


def save_cached_description(key: str, description: str) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CACHE_DIR / f"{key}.tmp"
    try:
        tmp.write_text(json.dumps({"description": description}), encoding="utf-8")
        os.replace(tmp, CACHE_DIR / f"{key}.json")
    except OSError:
        with suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise


def describe_frame_cached(frame: Frame, video_sha256: str, settings: VisionSettings, client: httpx.Client) -> str:
    key = frame_cache_key(video_sha256, frame.time, settings)
    cached = load_cached_description(key)
    if cached is not None:
        return cached
    description = describe_frame(frame, settings, client)
    try:
        save_cached_description(key, description)
    except OSError as e:  # a failed cache write must not lose a paid result or stop the other frames
        print(f"WARNING   could not save the vision cache for frame {frame.time:.1f} s: {e}", file=sys.stderr)
    return description


def describe_all(frames: List[Frame], video_sha256: str, settings: VisionSettings,
                 client: httpx.Client) -> List[str]:
    """Describe frames in parallel, in order, reusing cached descriptions. Once one frame fails,
    frames not yet started are skipped."""
    stop = threading.Event()

    def one(frame: Frame) -> Optional[str]:
        if stop.is_set():
            return None
        try:
            return describe_frame_cached(frame, video_sha256, settings, client)
        except Exception:
            stop.set()
            raise

    with ThreadPoolExecutor(settings.workers) as pool:
        futures = [pool.submit(one, f) for f in frames]
    errors = [f.exception() for f in futures if f.exception() is not None]
    if errors:
        raise errors[0]
    return [f.result() for f in futures]


def error_text(error: Exception) -> str:
    """A readable one-line reason for any error, with the last FFmpeg stderr line if there is one."""
    if isinstance(error, (OpenRouterError, VisionError)):
        return str(error)
    if isinstance(error, subprocess.CalledProcessError):  # name the tool, not its whole command line
        command = error.cmd if isinstance(error.cmd, (list, tuple)) else str(error.cmd).split()
        text = f"{Path(str(command[0])).stem if command else 'command'} failed (exit {error.returncode})"
        stderr = str(error.stderr or "").strip()
        return f"{text}: {stderr.splitlines()[-1]}" if stderr else text
    text = f"{type(error).__name__}: {error}"
    stderr = str(getattr(error, "stderr", None) or "").strip()
    return f"{text} ({stderr.splitlines()[-1]})" if stderr else text


def describe_video(media: MediaInfo, settings: VisionSettings = VISION,
                   client: Optional[httpx.Client] = None) -> VisionResult:
    """Sample frames, describe each one, and turn them into visual segments.
    Any failure (API, FFmpeg, a missing or bad frame) is raised as a VisionError."""
    try:
        api_key()  # fail before extracting frames if there is no key
        frames = sample_frames(media, settings)
    except Exception as e:
        raise VisionError(error_text(e)) from e
    if not frames:
        raise VisionError("no frames could be extracted from the video")
    http = client or httpx.Client(timeout=TIMEOUT_S)
    try:
        descriptions = describe_all(frames, media.sha256, settings, http)
    except Exception as e:
        raise VisionError(error_text(e)) from e
    finally:
        if client is None:
            http.close()
    return VisionResult(frames_to_segments(frames, descriptions, media.duration), is_stub=False)


def overlap(a: Segment, b: Segment) -> float:
    return max(0.0, min(a.end, b.end) - max(a.start, b.start))


def merge_segments(text_segments: List[Segment], visual_segments: List[Segment]) -> List[Segment]:
    """For the "both" route: each text segment takes the visual description it overlaps most;
    visual segments that overlap no speech are kept as visual-only segments."""
    merged = []
    for t in text_segments:
        best = max(visual_segments, key=lambda v: overlap(t, v), default=None)
        visual = best.visual if best is not None and overlap(t, best) > 0 else None
        merged.append(t.model_copy(update={"visual": visual}))
    for v in visual_segments:
        if not any(overlap(v, t) > 0 for t in text_segments):
            merged.append(v)
    return sorted(merged, key=lambda s: s.start)
