"""The pipeline stages. Each stage reads one file and writes one file in the job folder:

    <job_dir>/understanding.json   (written by understanding)
    <job_dir>/clips.json           (written by clip picking)
    <job_dir>/out/clips/<id>.mp4   (written by render)
"""
from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parent.parent


class StageError(Exception):
    """A stage failed; the message is shown to whoever polls the job."""


@dataclass(frozen=True)
class StageContext:
    job_id: str
    source: Path
    job_dir: Path
    render_options: tuple[str, ...] = ()  # extra render arguments, e.g. ("--hook-style", "lime")


# A stage returns a list of warnings (or None) and raises StageError on failure.
StageFn = Callable[[StageContext], "list[str] | None"]


@dataclass(frozen=True)
class Stage:
    name: str
    run: StageFn


def _run_module(args: list[str], what: str) -> None:
    """Run `python -m <args>` from the repo root; raise StageError with the error tail on failure."""
    proc = subprocess.run(
        [sys.executable, "-m", *args], capture_output=True, text=True, cwd=REPO_ROOT,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    if proc.returncode != 0:
        tail = "\n".join((proc.stderr or proc.stdout).strip().splitlines()[-4:])
        raise StageError(f"{what} failed: {tail}")


def understanding_stage(ctx: StageContext) -> list[str] | None:
    _run_module(
        ["understanding.run", str(ctx.source), "--id", ctx.job_id, "--out", str(ctx.job_dir)],
        "understanding",
    )
    if not (ctx.job_dir / "understanding.json").is_file():
        raise StageError("understanding finished but understanding.json was not written")
    return None


def clip_picking_stage(ctx: StageContext) -> list[str] | None:
    understanding = ctx.job_dir / "understanding.json"
    if not understanding.is_file():
        raise StageError("understanding.json is missing; understanding must write it first")
    _run_module(["decision", str(understanding), str(ctx.job_dir / "clips.json")], "clip picking")
    if not (ctx.job_dir / "clips.json").is_file():
        raise StageError("clip picking finished but clips.json was not written")
    return None


def render_stage(ctx: StageContext) -> list[str] | None:
    clips_json = ctx.job_dir / "clips.json"
    if not clips_json.is_file():
        raise StageError("clips.json is missing; clip picking must write it first")

    proc = subprocess.run(
        [sys.executable, "-m", "render", str(clips_json), str(ctx.job_dir / "out"),
         "--source", str(ctx.source), *ctx.render_options],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    # render exit codes: 0 all ok, 1 some clips failed, 2 bad input / no ffmpeg
    if proc.returncode == 0:
        return None
    if proc.returncode == 1:
        return [ln.strip() for ln in proc.stderr.splitlines() if "FAILED" in ln]
    tail = "\n".join((proc.stderr or proc.stdout).strip().splitlines()[-4:])
    raise StageError(f"render failed: {tail}")


def default_stages() -> list[Stage]:
    return [
        Stage("understanding", understanding_stage),
        Stage("clip_picking", clip_picking_stage),
        Stage("render", render_stage),
    ]
