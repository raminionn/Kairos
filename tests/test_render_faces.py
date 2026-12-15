"""Face-guided crop on generated video: the left half of the frame is red, the right half blue.
A crop around a face on the left comes out red, on the right blue, and the centre crop is mixed."""
import json
import shutil
import subprocess

import pytest

from render.cli import main

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg not installed",
)

LEFT, RIGHT = 0.2, 0.8


def make_split_video(path, seconds=20):
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c=red:size=640x720:rate=25:duration={seconds}",
        "-f", "lavfi", "-i", f"color=c=blue:size=640x720:rate=25:duration={seconds}",
        "-filter_complex", "[0:v][1:v]hstack=inputs=2[v]", "-map", "[v]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
    ], check=True)


def write_faces(folder, centre_at, seconds=20):
    """centre_at(t) gives the face centre at source time t (None = no face)."""
    samples = []
    for i in range(seconds * 2):
        c = centre_at(i / 2)
        samples.append({"t": i / 2, "faces": [] if c is None else
                        [{"x": c - 0.05, "y": 0.2, "w": 0.1, "h": 0.25, "score": 0.9}]})
    (folder / "faces.json").write_text(json.dumps({
        "video_id": "fake", "duration": seconds, "width": 1280, "height": 720,
        "sample_rate": 2.0, "samples": samples}))


def write_shots(folder, cuts, seconds=20):
    edges = [0.0] + cuts + [float(seconds)]
    (folder / "understanding.json").write_text(json.dumps({
        "video_id": "fake", "duration": seconds, "route": "transcript", "speech_ratio": 0.9,
        "asr_confidence": 0.9, "words": [], "segments": [],
        "shots": [{"start": a, "end": b} for a, b in zip(edges, edges[1:])]}))


def render(tmp_path, start, end):
    src = tmp_path / "in.mp4"
    if not src.exists():
        make_split_video(src)
    cj = tmp_path / "clips.json"
    cj.write_text(json.dumps([{"id": "a", "start": start, "end": end, "rank": 1}]))
    assert main([str(cj), str(tmp_path / "out"), "--source", str(src)]) == 0
    return tmp_path / "out/clips/a.mp4"


def colour_at(video, t):
    """Average colour of the output frame at clip time t: 'red', 'blue' or 'mixed'."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t}", "-i", str(video), "-frames:v", "1",
                          "-vf", "scale=1:1:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    r, _, b = raw[:3]
    return "red" if r > 200 and b < 60 else "blue" if b > 200 and r < 60 else "mixed"


def test_no_faces_file_keeps_the_centre_crop(tmp_path):
    assert colour_at(render(tmp_path, 2, 6), 2.0) == "mixed"


def test_crop_follows_a_face_on_the_left(tmp_path):
    write_faces(tmp_path, lambda t: LEFT)
    assert colour_at(render(tmp_path, 2, 6), 2.0) == "red"


def test_crop_follows_a_face_on_the_right(tmp_path):
    write_faces(tmp_path, lambda t: RIGHT)
    assert colour_at(render(tmp_path, 2, 6), 2.0) == "blue"


def test_clip_late_in_the_video_follows_its_own_time(tmp_path):
    write_faces(tmp_path, lambda t: LEFT if t < 15 else RIGHT)
    video = render(tmp_path, 10, 20)
    assert colour_at(video, 1.0) == "red"    # source 11 s
    assert colour_at(video, 9.0) == "blue"   # source 19 s


def test_clip_late_in_the_video_jumps_at_the_cut(tmp_path):
    write_faces(tmp_path, lambda t: LEFT if t < 15 else RIGHT)
    write_shots(tmp_path, [15.0])
    video = render(tmp_path, 10, 20)
    assert colour_at(video, 4.7) == "red"    # source 14.7 s, just before the cut
    assert colour_at(video, 5.3) == "blue"   # source 15.3 s, just after it


def test_clip_without_faces_keeps_the_centre_crop(tmp_path):
    write_faces(tmp_path, lambda t: LEFT if t >= 15 else None)
    assert colour_at(render(tmp_path, 2, 6), 2.0) == "mixed"


def test_bad_faces_file_keeps_the_centre_crop(tmp_path):
    (tmp_path / "faces.json").write_text("not json")
    assert colour_at(render(tmp_path, 2, 6), 2.0) == "mixed"
