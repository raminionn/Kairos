"""Thin wrappers around the ffmpeg / ffprobe command line tools."""
from __future__ import annotations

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
