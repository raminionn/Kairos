"""Job model and an in-memory job store.

State lives in memory, so jobs are lost when the server restarts. Swap
JobStore for a Redis/DB-backed class later; nothing else imports its internals.
"""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field

PENDING, RUNNING, DONE, FAILED, SKIPPED = "pending", "running", "done", "failed", "skipped"


@dataclass
class StageState:
    name: str
    status: str = PENDING
    error: str | None = None
    started_at: float | None = None
    finished_at: float | None = None


@dataclass
class Job:
    id: str
    source: str
    stages: list[StageState]
    status: str = "queued"  # queued | running | done | failed
    error: str | None = None
    warnings: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        done = sum(1 for s in self.stages if s.status == DONE)
        return {
            "id": self.id,
            "source": self.source,
            "status": self.status,
            "error": self.error,
            "warnings": list(self.warnings),
            # Real progress: finished stages out of total. No fake percentages.
            "progress": {"stages_done": done, "stages_total": len(self.stages)},
            "stages": [
                {"name": s.name, "status": s.status, "error": s.error} for s in self.stages
            ],
        }


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, source: str, stage_names: list[str]) -> str:
        job = Job(id=uuid.uuid4().hex[:12], source=source,
                  stages=[StageState(n) for n in stage_names])
        with self._lock:
            self._jobs[job.id] = job
        return job.id

    def snapshot(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.to_dict() if job else None

    def set_job(self, job_id: str, status: str, error: str | None = None) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status, job.error = status, error

    def set_stage(self, job_id: str, index: int, status: str, error: str | None = None) -> None:
        with self._lock:
            stage = self._jobs[job_id].stages[index]
            stage.status, stage.error = status, error
            if status == RUNNING:
                stage.started_at = time.time()
            elif status in (DONE, FAILED):
                stage.finished_at = time.time()

    def skip_remaining(self, job_id: str, from_index: int) -> None:
        with self._lock:
            for stage in self._jobs[job_id].stages[from_index:]:
                stage.status = SKIPPED

    def add_warnings(self, job_id: str, warnings: list[str]) -> None:
        with self._lock:
            self._jobs[job_id].warnings.extend(warnings)
