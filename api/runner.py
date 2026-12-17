"""Runs a job's stages in order, in a background thread."""
from __future__ import annotations

import threading
from pathlib import Path

from api.jobs import DONE, FAILED, RUNNING, JobStore
from api.stages import Stage, StageContext, StageError


def run_job(store: JobStore, job_id: str, source: Path, job_dir: Path, stages: list[Stage],
            render_options: tuple[str, ...] = ()) -> None:
    job_dir.mkdir(parents=True, exist_ok=True)
    ctx = StageContext(job_id=job_id, source=source, job_dir=job_dir, render_options=render_options)
    store.set_job(job_id, "running")

    for i, stage in enumerate(stages):
        store.set_stage(job_id, i, RUNNING)
        try:
            warnings = stage.run(ctx)
        except StageError as exc:
            _fail(store, job_id, i, str(exc))
            return
        except Exception as exc:  # a bug in a stage must not leave the job stuck
            _fail(store, job_id, i, f"unexpected error: {exc!r}")
            return
        if warnings:
            store.add_warnings(job_id, warnings)
        store.set_stage(job_id, i, DONE)

    store.set_job(job_id, "done")


def _fail(store: JobStore, job_id: str, index: int, message: str) -> None:
    store.set_stage(job_id, index, FAILED, message)
    store.skip_remaining(job_id, index + 1)
    store.set_job(job_id, "failed", message)


def start_job(store: JobStore, job_id: str, source: Path, job_dir: Path,
              stages: list[Stage], background: bool = True,
              render_options: tuple[str, ...] = ()) -> None:
    args = (store, job_id, source, job_dir, stages, render_options)
    if background:
        threading.Thread(target=run_job, args=args, daemon=True).start()
    else:
        run_job(*args)
