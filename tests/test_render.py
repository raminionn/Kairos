import json
import shutil
import subprocess

import pytest

from render.cli import main
from render.ffmpeg import probe_duration

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg not installed",
)


def make_video(path, seconds=6, audio=True):
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
           "-i", f"testsrc=size=1280x720:rate=25:duration={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", "-c:a", "aac"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, check=True)


def probe_size(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True).stdout.strip()
    return tuple(int(x) for x in out.split(","))


def write_clips(tmp_path, clips):
    p = tmp_path / "clips.json"
    p.write_text(json.dumps(clips))
    return p


def test_renders_vertical_clip_and_thumbnail(tmp_path):
    src = tmp_path / "in.mp4"
    make_video(src)
    cj = write_clips(tmp_path, [{"id": "a", "start": 1, "end": 4, "rank": 1}])
    code = main([str(cj), str(tmp_path / "out"), "--source", str(src)])
    assert code == 0
    mp4, jpg = tmp_path / "out/clips/a.mp4", tmp_path / "out/clips/a.jpg"
    assert probe_size(mp4) == (1080, 1920)
    assert abs(probe_duration(mp4) - 3) < 0.3
    assert jpg.stat().st_size > 0


def test_video_without_audio(tmp_path):
    src = tmp_path / "silent.mp4"
    make_video(src, audio=False)
    cj = write_clips(tmp_path, [{"id": "a", "start": 0, "end": 2, "rank": 1}])
    assert main([str(cj), str(tmp_path / "out"), "--source", str(src)]) == 0


def test_one_bad_clip_does_not_stop_others(tmp_path):
    src = tmp_path / "in.mp4"
    make_video(src, seconds=6)
    cj = write_clips(tmp_path, [
        {"id": "good", "start": 0, "end": 2, "rank": 1},
        {"id": "toolong", "start": 4, "end": 99, "rank": 2},
    ])
    assert main([str(cj), str(tmp_path / "out"), "--source", str(src)]) == 1
    assert (tmp_path / "out/clips/good.mp4").exists()
    assert not (tmp_path / "out/clips/toolong.mp4").exists()


def test_missing_source(tmp_path):
    cj = write_clips(tmp_path, [{"id": "a", "start": 0, "end": 2, "rank": 1}])
    assert main([str(cj), str(tmp_path / "out"), "--source", str(tmp_path / "nope.mp4")]) == 2
