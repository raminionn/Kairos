"""Thin wrappers around the ffmpeg / ffprobe command line tools."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


class FFmpegError(RuntimeError):
    """ffmpeg or ffprobe is missing or a command failed."""


def require_tools() -> None:
    missing = [t for t in ("ffmpeg", "ffprobe") if shutil.which(t) is None]
    if missing:
        raise FFmpegError(
            f"{' and '.join(missing)} not found on PATH. "
            "Install FFmpeg (Windows: winget install Gyan.FFmpeg) and reopen the terminal."
        )


def run(cmd: list[str], cwd: str | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-6:])
        raise FFmpegError(f"{cmd[0]} failed (exit {proc.returncode}):\n{tail}")
    return proc


def probe_duration(video: Path) -> float:
    """Length of the video in seconds."""
    out = run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video),
    ]).stdout.strip()
    try:
        return float(out)
    except ValueError as exc:
        raise FFmpegError(f"could not read duration of {video}") from exc


def probe_fps(video: Path) -> str:
    """Frame rate of the first video stream as FFmpeg writes it (e.g. "30000/1001")."""
    out = run([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=avg_frame_rate", "-of", "default=noprint_wrappers=1:nokey=1", str(video),
    ]).stdout.strip()
    num, _, den = out.partition("/")
    try:
        if float(num) > 0 and float(den or 1) > 0:
            return out
    except ValueError:
        pass
    return "30"


def probe_size(video: Path) -> tuple[int, int]:
    """(width, height) of the first video stream as it is DISPLAYED (phone
    videos often store a sideways picture plus a rotation flag)."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_streams", "-of", "json", str(video)]).stdout
    try:
        stream = json.loads(out)["streams"][0]
        width, height = int(stream["width"]), int(stream["height"])
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise FFmpegError(f"could not read the picture size of {video}") from exc

    rotation = 0
    try:
        rotation = int(float(stream.get("tags", {}).get("rotate", 0)))
    except (TypeError, ValueError):
        pass
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            rotation = int(float(side["rotation"]))
    if abs(rotation) % 180 == 90:
        width, height = height, width
    return width, height
