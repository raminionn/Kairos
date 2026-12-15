"""Shot boundaries: the video split into camera shots at hard cuts.

The detector is cut_times(). It is the only function that runs FFmpeg, so PySceneDetect
can replace it later without changing the rest.
"""

import re
import subprocess
from pathlib import Path
from typing import List

from contracts import Shot
from understanding.config import SHOTS, ShotSettings
from understanding.ingest import require_tool

PTS_TIME = re.compile(r"pts_time:\s*([0-9]+(?:\.[0-9]+)?)")


def cut_times(src: Path, settings: ShotSettings = SHOTS) -> List[float]:
    """Times (seconds) where FFmpeg's scene score is above the threshold."""
    filters = f"scale={settings.analysis_width}:-2,select='gt(scene,{settings.threshold})',showinfo"
    cmd = [require_tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(src),
           "-an", "-sn", "-dn", "-vf", filters, "-f", "null", "-"]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return [float(m.group(1)) for line in result.stderr.splitlines()
            if "showinfo" in line and (m := PTS_TIME.search(line))]


def cuts_to_shots(cuts: List[float], duration: float, min_shot_s: float = SHOTS.min_shot_s) -> List[Shot]:
    """Turn cut times into shots that cover 0..duration, sorted, each at least min_shot_s long
    (except a video shorter than that, which is one shot)."""
    if duration <= 0:
        return []
    bounds = [0.0]
    for t in sorted(cuts):
        if t - bounds[-1] >= min_shot_s and duration - t >= min_shot_s:
            bounds.append(round(t, 3))
    bounds.append(round(duration, 3))
    return [Shot(start=a, end=b) for a, b in zip(bounds, bounds[1:]) if b > a]


def detect_shots(src: Path, duration: float, settings: ShotSettings = SHOTS) -> List[Shot]:
    """Shots for the video at src. duration comes from media.json."""
    return cuts_to_shots(cut_times(src, settings), duration, settings.min_shot_s)
