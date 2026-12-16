import json
import shutil
import subprocess

import pytest

from render.cli import main
from render.clip import DEFAULT_BACKGROUND, fit_size, needs_background, render_clip
from render.ffmpeg import FFmpegError
from render.models import Clip
from render.pipeline import render_all

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def dark_video(path, w, h, seconds=3):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    f"color=c=0x202020:size={w}x{h}:rate=25:duration={seconds}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)


def frame(path, t=1.0):
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout


def red_avg(raw, x, y, size=20, width=1080):
    vals = [raw[((y + j) * width + (x + i)) * 3] for j in range(size) for i in range(size)]
    return sum(vals) / len(vals)


def size(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return tuple(int(v) for v in out.split(","))


def test_bundled_background_exists():
    assert DEFAULT_BACKGROUND.is_file()


@pytest.mark.parametrize("w,h", [(1280, 720), (320, 180)])  # wide, and too small
def test_wide_or_small_video_sits_on_the_background(tmp_path, w, h):
    src, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    dark_video(src, w, h)
    render_clip(src, Clip("c", 0, 2, 1), out)
    assert size(out) == (1080, 1920)
    raw = frame(out)
    assert red_avg(raw, 5, 5) > 200          # corner shows the light background
    assert red_avg(raw, 530, 950) < 80       # middle is the video
    assert red_avg(raw, 5, 1890) > 200       # and so is the bottom edge


def test_full_size_video_covers_the_background(tmp_path):
    src, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    dark_video(src, 1080, 1920)
    render_clip(src, Clip("c", 0, 2, 1), out)
    raw = frame(out)
    assert red_avg(raw, 5, 5) < 80 and red_avg(raw, 1050, 1890) < 80


def test_no_background_flag_crops_to_fill(tmp_path):
    src = tmp_path / "in.mp4"
    dark_video(src, 1280, 720)
    cj = tmp_path / "clips.json"
    cj.write_text(json.dumps([{"id": "a", "start": 0, "end": 2, "rank": 1}]))
    assert main([str(cj), str(tmp_path / "out"), "--source", str(src), "--no-background"]) == 0
    assert red_avg(frame(tmp_path / "out/clips/a.mp4"), 5, 5) < 80


def test_missing_background_is_a_clear_error(tmp_path):
    src = tmp_path / "in.mp4"
    dark_video(src, 640, 360)
    with pytest.raises(FFmpegError, match="background image not found"):
        render_all([Clip("a", 0, 2, 1)], src, tmp_path / "out", background=tmp_path / "nope.jpg")


def test_card_has_rounded_corners(tmp_path):
    src, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    dark_video(src, 1280, 720)                     # fits as a 1080x608 card, top edge at y=656
    render_clip(src, Clip("c", 0, 2, 1), out)
    raw = frame(out)
    assert red_avg(raw, 0, 656, size=4) > 200       # the very corner is cut away (background shows)
    assert red_avg(raw, 530, 660, size=4) < 80      # but the straight top edge is video
    assert red_avg(raw, 4, 800, size=4) < 80        # and so is the left edge away from the corner


def test_near_9_16_video_just_fills_the_frame(tmp_path):
    src, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    dark_video(src, 1060, 1920)                     # about 1.8% off 9:16
    render_clip(src, Clip("c", 0, 2, 1), out)
    raw = frame(out)
    assert red_avg(raw, 0, 0, size=4) < 80          # no card, no rounded corner, no background


def test_sizing_helpers():
    assert needs_background(1920, 1080) and needs_background(640, 360)
    assert not needs_background(1080, 1920) and not needs_background(720, 1280)
    assert fit_size(1920, 1080) == (1080, 608)
    assert fit_size(320, 180) == (1080, 608)
