import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from contracts import MediaInfo
from understanding import vision
from understanding.config import VisionSettings
from understanding.vision import frame_times, sample_frames

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not on PATH")


def test_one_frame_every_interval():
    assert frame_times(12.0, 5.0, 120) == [0.0, 5.0, 10.0]
    assert frame_times(10.0, 5.0, 120) == [0.0, 5.0]


def test_long_video_is_spread_over_max_frames():
    times = frame_times(3600.0, 5.0, 120)
    assert len(times) == 120 and times[1] == 30.0


def test_small_max_frames_for_testing():
    assert frame_times(600.0, 5.0, 5) == [0.0, 120.0, 240.0, 360.0, 480.0]


@pytest.mark.parametrize("duration,max_frames", [(0.0, 120), (10.0, 0)])
def test_no_frames(duration, max_frames):
    assert frame_times(duration, 5.0, max_frames) == []


def make_video(path: Path, rotation: int = 0) -> None:
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=10",
           "-t", "3", "-c:v", "libx264", str(path)]
    subprocess.run(cmd, check=True)
    if rotation:
        rotated = path.with_name("rotated.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", str(rotation), "-i", str(path),
                        "-c", "copy", str(rotated)], check=True)
        rotated.replace(path)


def image_size(path: Path) -> tuple:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "json",
                          str(path)], capture_output=True, text=True, check=True).stdout
    stream = json.loads(out)["streams"][0]
    return stream["width"], stream["height"]


def media_for(name: str) -> MediaInfo:
    return MediaInfo(video_id="t1", source_path=name, sha256="0" * 64, duration=3.0, width=1280,
                     height=720, fps=10.0, has_audio=False, video_codec="h264")


@needs_ffmpeg
@pytest.mark.parametrize("rotation,expected", [(0, (768, 432)), (-90, (720, 1280))])
def test_sample_frames(tmp_path, monkeypatch, rotation, expected):
    monkeypatch.setattr(vision, "REPO_ROOT", tmp_path)
    make_video(tmp_path / "v.mp4", rotation)
    settings = replace(VisionSettings(), frame_interval_s=1.0)
    frames = sample_frames(media_for("v.mp4"), settings, out_dir=tmp_path / "frames")
    assert [f.time for f in frames] == [0.0, 1.0, 2.0]
    assert all(f.path.is_file() for f in frames)
    assert image_size(frames[0].path) == expected  # scaled to 768 wide; portrait stays upright


def test_estimate_cost():
    settings = VisionSettings(max_frames=120, price_in_per_mtok=0.10, price_out_per_mtok=0.40,
                              est_tokens_in_per_frame=1000, est_tokens_out_per_frame=50)
    frames, dollars = vision.estimate_cost(600.0, settings)  # 10 min video
    assert frames == 120 and dollars == pytest.approx(0.0144)
    assert vision.estimate_cost(600.0, replace(settings, max_frames=5)) == (5, pytest.approx(0.0006))
