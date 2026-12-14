"""HTTP API.

POST /jobs                     start a job for a local video path
GET  /jobs/{id}                status, per-stage status, real progress
GET  /jobs/{id}/results        clip list (only when the job is done)
GET  /jobs/{id}/clips/{name}   download one clip mp4 or thumbnail jpg
"""
from __future__ import annotations

import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from api.jobs import JobStore
from api.runner import start_job
from api.stages import REPO_ROOT, Stage, default_stages

SAFE_NAME = re.compile(r"^[\w\-]+\.(mp4|jpg)$")


class CreateJob(BaseModel):
    source: str


def create_app(store: JobStore | None = None, stages: list[Stage] | None = None,
               jobs_dir: Path | None = None, background: bool = True) -> FastAPI:
    store = store or JobStore()
    stages = stages or default_stages()
    jobs_dir = jobs_dir or REPO_ROOT / "jobs"
    app = FastAPI(title="Kairos api")

    def job_or_404(job_id: str) -> dict:
        snap = store.snapshot(job_id)
        if snap is None:
            raise HTTPException(404, "job not found")
        return snap

    @app.post("/jobs", status_code=202)
    def create_job(body: CreateJob) -> dict:
        source = Path(body.source)
        if not source.is_file():
            raise HTTPException(400, f"source video not found: {body.source}")
        job_id = store.create(str(source), [s.name for s in stages])
        start_job(store, job_id, source, jobs_dir / job_id, stages, background)
        return store.snapshot(job_id)

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str) -> dict:
        return job_or_404(job_id)

    @app.get("/jobs/{job_id}/results")
    def get_results(job_id: str) -> dict:
        snap = job_or_404(job_id)
        if snap["status"] != "done":
            raise HTTPException(409, f"job is {snap['status']}, results are not ready")
        clips_dir = jobs_dir / job_id / "out" / "clips"
        clips = []
        for mp4 in sorted(clips_dir.glob("*.mp4")):
            jpg = mp4.with_suffix(".jpg")
            clips.append({
                "id": mp4.stem,
                "video_url": f"/jobs/{job_id}/clips/{mp4.name}",
                "thumbnail_url": f"/jobs/{job_id}/clips/{jpg.name}" if jpg.exists() else None,
            })
        return {"job_id": job_id, "warnings": snap["warnings"], "clips": clips}

    @app.get("/jobs/{job_id}/clips/{name}")
    def get_clip(job_id: str, name: str) -> FileResponse:
        job_or_404(job_id)
        if not SAFE_NAME.match(name):
            raise HTTPException(400, "invalid file name")
        path = jobs_dir / job_id / "out" / "clips" / name
        if not path.is_file():
            raise HTTPException(404, "file not found")
        return FileResponse(path)

    return app


app = create_app()
