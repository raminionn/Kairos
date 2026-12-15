import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from contracts import MediaInfo
from understanding import faces as faces_module
from understanding.config import FACES, REPO_ROOT, FaceSettings
from understanding.faces import (analysis_size, detect_faces, detect_faces_in_frame, load_detector,
                                 sample_times, upright_size)

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not on PATH")
REAL_MODEL = REPO_ROOT / "data" / "models" / FACES.model_file


class FakeDetector:
    """Stands in for YuNet: returns fixed rows (x, y, w, h, 10 landmark values, score)."""

    def __init__(self, rows=None):
        self.rows = rows
        self.sizes = []

    def setInputSize(self, size):
        self.sizes.append(size)

    def detect(self, image):
        rows = None if self.rows is None else np.array(self.rows, dtype=np.float32)
        return 1, rows


def row(x, y, w, h, score):
    return [x, y, w, h] + [0.0] * 10 + [score]


# --- sample times and sizes

@pytest.mark.parametrize("duration,rate,expected", [
    (2.0, 2.0, [0.0, 0.5, 1.0, 1.5]),
    (2.2, 2.0, [0.0, 0.5, 1.0, 1.5, 2.0]),
    (0.3, 2.0, [0.0]),
    (0.0, 2.0, []),
])
def test_sample_times(duration, rate, expected):
    assert sample_times(duration, rate) == expected


@pytest.mark.parametrize("size,width,expected", [
    ((1280, 720), 640, (640, 360)),
    ((720, 1280), 640, (640, 1138)),
    ((360, 640), 640, (360, 640)),   # already narrow enough
    ((1280, 720), 0, (1280, 720)),   # 0 means real size
])
def test_analysis_size(size, width, expected):
    assert analysis_size(*size, width) == expected


def media(rotation=0, source="data/videos/x.mp4", width=1280, height=720, duration=3.0):
    return MediaInfo(video_id="x", source_path=source, sha256="0" * 64, duration=duration, width=width,
                     height=height, fps=10.0, rotation=rotation, has_audio=False, video_codec="h264")


def test_upright_size_swaps_for_portrait_rotation():
    assert upright_size(media(0)) == (1280, 720)
    assert upright_size(media(90)) == (720, 1280)
    assert upright_size(media(180)) == (1280, 720)


# --- one frame

def test_boxes_become_fractions_largest_first():
    image = np.zeros((100, 200, 3), np.uint8)
    detector = FakeDetector([row(20, 10, 40, 30, 0.9), row(100, 20, 80, 60, 0.8)])
    boxes = detect_faces_in_frame(detector, image)
    assert detector.sizes == [(200, 100)]
    assert [(b.x, b.y, b.w, b.h, b.score) for b in boxes] == [(0.5, 0.2, 0.4, 0.6, 0.8), (0.1, 0.1, 0.2, 0.3, 0.9)]


def test_boxes_are_clipped_to_the_frame():
    image = np.zeros((100, 200, 3), np.uint8)
    box = detect_faces_in_frame(FakeDetector([row(-10, -5, 50, 40, 0.9)]), image)[0]
    assert (box.x, box.y, box.w, box.h) == (0.0, 0.0, 0.2, 0.35)


def test_small_and_weak_faces_are_dropped():
    image = np.zeros((100, 200, 3), np.uint8)
    settings = FaceSettings(score_threshold=0.6, min_face_frac=0.05)
    detector = FakeDetector([row(0, 0, 10, 4, 0.9), row(50, 50, 20, 20, 0.5), row(100, 10, 30, 30, 0.7)])
    assert [b.x for b in detect_faces_in_frame(detector, image, settings)] == [0.5]


def test_no_faces():
    assert detect_faces_in_frame(FakeDetector(None), np.zeros((10, 10, 3), np.uint8)) == []


@pytest.mark.skipif(not REAL_MODEL.is_file(), reason="YuNet model not downloaded into data/models")
def test_real_yunet_finds_no_face_in_a_generated_image():
    image = np.zeros((360, 640, 3), np.uint8)
    image[:, :320] = (40, 160, 220)
    assert detect_faces_in_frame(load_detector(REAL_MODEL), image) == []


# --- whole video (generated, no real videos)

def make_video(path: Path, rotation: int = 0) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=10",
                    "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
    if rotation:
        rotated = path.with_name("rotated.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", str(rotation), "-i", str(path),
                        "-c", "copy", str(rotated)], check=True)
        rotated.replace(path)


@needs_ffmpeg
@pytest.mark.parametrize("rotation,upright,analysed", [(0, (1280, 720), (640, 360)), (90, (720, 1280), (640, 1138))])
def test_detect_faces_on_a_generated_video(tmp_path, monkeypatch, rotation, upright, analysed):
    make_video(tmp_path / "v.mp4", rotation)
    monkeypatch.setattr(faces_module, "REPO_ROOT", tmp_path)
    detector = FakeDetector([row(64, 36, 64, 72, 0.9)])
    result = detect_faces(media(rotation, source="v.mp4"), FaceSettings(sample_rate=2.0, analysis_width=640), detector)
    assert (result.width, result.height) == upright
    assert [s.t for s in result.samples] == [0.0, 0.5, 1.0, 1.5, 2.0, 2.5]
    assert set(detector.sizes) == {analysed}
    assert all(len(s.faces) == 1 for s in result.samples)


@needs_ffmpeg
def test_missing_video_is_an_ffmpeg_error(tmp_path, monkeypatch):
    monkeypatch.setattr(faces_module, "REPO_ROOT", tmp_path)
    with pytest.raises(subprocess.CalledProcessError):
        detect_faces(media(source="missing.mp4"), detector=FakeDetector())
