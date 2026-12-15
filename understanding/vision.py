"""Vision path: sample frames from the video and describe them with a hosted VLM through OpenRouter.

STUB: describe_video returns no segments and is_stub=True. To build the real version, implement
describe_frame, then make describe_video return is_stub=False.
"""

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from contracts import MediaInfo, Segment
from understanding.config import REPO_ROOT, VISION, WORK_DIR, VisionSettings
from understanding.ingest import require_tool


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


def describe_frame(frame: Frame, settings: VisionSettings = VISION) -> str:
    """Send one frame to settings.model through OpenRouter (key from OPENROUTER_API_KEY in .env)
    and return a one-sentence description of what is on screen."""
    raise NotImplementedError("the VLM call is not built yet")


def frames_to_segments(frames: List[Frame], descriptions: List[str], duration: float) -> List[Segment]:
    """Each description covers from its frame's time until the next frame (the last one until the end)."""
    ends = [f.time for f in frames[1:]] + [duration]
    return [
        Segment(start=f.time, end=end, text=None, visual=d)
        for f, end, d in zip(frames, ends, descriptions)
        if end > f.time
    ]


def describe_video(media: MediaInfo, settings: VisionSettings = VISION) -> VisionResult:
    """Real version:
        frames = sample_frames(media, settings)
        descriptions = [describe_frame(f, settings) for f in frames]
        return VisionResult(frames_to_segments(frames, descriptions, media.duration), is_stub=False)
    """
    return VisionResult(segments=[], is_stub=True)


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
