"""Face detection with OpenCV YuNet: every face found, a few times per second, for faces.json.

load_detector() and detect_faces_in_frame() are the only functions that know about YuNet,
so another detector can replace them later without changing the rest.
"""

import subprocess
from contextlib import closing
from pathlib import Path
from typing import Any, Iterator, List, Optional, Tuple

import cv2
import numpy as np

from contracts import MediaInfo
from contracts.faces import FaceBox, Faces, FaceSample
from understanding.config import FACES, REPO_ROOT, FaceSettings
from understanding.ingest import require_tool
from understanding.model_files import face_model

cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)  # hides a harmless "new graph engine" warning


def sample_times(duration: float, sample_rate: float) -> List[float]:
    """0, 1/rate, 2/rate, ... up to (not including) the end of the video."""
    if duration <= 0 or sample_rate <= 0:
        return []
    count = int(duration * sample_rate - 1e-9) + 1
    return [round(i / sample_rate, 3) for i in range(count)]


def upright_size(media: MediaInfo) -> Tuple[int, int]:
    """Frame size as shown on screen: width and height swap for 90 and 270 degree rotation."""
    if media.rotation in (90, 270):
        return media.height, media.width
    return media.width, media.height


def analysis_size(width: int, height: int, analysis_width: int) -> Tuple[int, int]:
    """Size the frames are scaled to before detection (even numbers, aspect ratio kept)."""
    if analysis_width <= 0 or width <= analysis_width:
        return width, height
    scaled_height = max(2, round(height * analysis_width / width / 2) * 2)
    return analysis_width, scaled_height


def load_detector(model_path: Path, settings: FaceSettings = FACES) -> Any:
    return cv2.FaceDetectorYN.create(str(model_path), "", (320, 320),
                                     settings.score_threshold, settings.nms_threshold, 5000)


def detect_faces_in_frame(detector: Any, image: np.ndarray, settings: FaceSettings = FACES) -> List[FaceBox]:
    """All faces in one BGR image, as fractions of the image, largest first."""
    height, width = image.shape[:2]
    detector.setInputSize((width, height))
    _, found = detector.detect(image)
    boxes = []
    for row in [] if found is None else found:
        x0, y0 = max(0.0, float(row[0])), max(0.0, float(row[1]))
        x1, y1 = min(float(width), float(row[0] + row[2])), min(float(height), float(row[1] + row[3]))
        score = float(row[14])
        if x1 <= x0 or y1 <= y0 or score < settings.score_threshold:
            continue
        if (y1 - y0) / height < settings.min_face_frac:
            continue
        boxes.append(FaceBox(x=round(x0 / width, 4), y=round(y0 / height, 4),
                             w=round((x1 - x0) / width, 4), h=round((y1 - y0) / height, 4),
                             score=round(min(score, 1.0), 3)))
    return sorted(boxes, key=lambda b: b.w * b.h, reverse=True)


def read_frames(src: Path, sample_rate: float, size: Tuple[int, int]) -> Iterator[np.ndarray]:
    """Frames at sample_rate per second, upright (FFmpeg applies the rotation) and scaled to size."""
    width, height = size
    cmd = [require_tool("ffmpeg"), "-v", "error", "-i", str(src), "-an", "-sn", "-dn",
           "-vf", f"fps={sample_rate},scale={width}:{height}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    frame_bytes = width * height * 3
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        while True:
            buffer = proc.stdout.read(frame_bytes)
            if len(buffer) < frame_bytes:
                break
            yield np.frombuffer(buffer, np.uint8).reshape(height, width, 3)
        proc.stdout.close()
        error = proc.stderr.read().decode(errors="replace").strip()
        if proc.wait() != 0:
            raise subprocess.CalledProcessError(proc.returncode, cmd, stderr=error)


def detect_faces(media: MediaInfo, settings: FaceSettings = FACES, detector: Optional[Any] = None) -> Faces:
    """faces.json content for the video in media.json."""
    detector = detector or load_detector(face_model(settings), settings)
    width, height = upright_size(media)
    size = analysis_size(width, height, settings.analysis_width)
    times = sample_times(media.duration, settings.sample_rate)
    with closing(read_frames(REPO_ROOT / media.source_path, settings.sample_rate, size)) as frames:
        samples = [FaceSample(t=t, faces=detect_faces_in_frame(detector, frame, settings))
                   for t, frame in zip(times, frames)]
    return Faces(video_id=media.video_id, duration=media.duration, width=width, height=height,
                 sample_rate=settings.sample_rate, samples=samples)
