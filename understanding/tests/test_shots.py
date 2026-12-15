import shutil
import subprocess
from pathlib import Path

import pytest

from understanding.shots import cuts_to_shots, detect_shots

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not on PATH")


def spans(shots):
    return [(s.start, s.end) for s in shots]


def test_no_cuts_is_one_shot():
    assert spans(cuts_to_shots([], 10.0)) == [(0.0, 10.0)]


def test_cuts_split_the_video():
    assert spans(cuts_to_shots([4.0, 2.0], 6.0)) == [(0.0, 2.0), (2.0, 4.0), (4.0, 6.0)]


def test_cuts_too_close_or_outside_are_ignored():
    cuts = [0.0, 0.2, 3.0, 3.1, 9.8, 12.0, -1.0]
    assert spans(cuts_to_shots(cuts, 10.0, min_shot_s=0.5)) == [(0.0, 3.0), (3.0, 10.0)]


def test_very_short_video_is_one_shot():
    assert spans(cuts_to_shots([0.1], 0.3)) == [(0.0, 0.3)]


def test_no_duration_no_shots():
    assert cuts_to_shots([1.0], 0.0) == []


def make_cut_video(path: Path) -> None:
    """6 s at 10 fps: red, then a moving test pattern, then blue, with hard cuts at 2 s and 4 s."""
    inputs = ["color=c=red:size=320x240:rate=10:d=2",
              "testsrc=size=320x240:rate=10:d=2",
              "color=c=blue:size=320x240:rate=10:d=2"]
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for src in inputs:
        cmd += ["-f", "lavfi", "-i", src]
    cmd += ["-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]", "-map", "[v]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, check=True)


@needs_ffmpeg
def test_detect_shots_finds_hard_cuts(tmp_path):
    video = tmp_path / "cuts.mp4"
    make_cut_video(video)
    shots = detect_shots(video, 6.0)
    assert len(shots) == 3
    assert shots[0].start == 0.0 and shots[-1].end == 6.0
    assert shots[1].start == pytest.approx(2.0, abs=0.15)
    assert shots[2].start == pytest.approx(4.0, abs=0.15)
    assert all(a.end == b.start for a, b in zip(shots, shots[1:]))


@needs_ffmpeg
def test_detect_shots_on_a_single_shot(tmp_path):
    video = tmp_path / "still.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=green:size=320x240:rate=10:d=3",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)], check=True)
    assert spans(detect_shots(video, 3.0)) == [(0.0, 3.0)]
