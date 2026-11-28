"""In-memory async jobs for long API ops (start / rotate)."""

from __future__ import annotations

import threading
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"


@dataclass
class Job:
    id: str
    kind: str
    status: JobStatus = JobStatus.PENDING
    created_at: datetime = field(default_factory=datetime.utcnow)
    finished_at: datetime | None = None
    result: Any = None
    error: str | None = None


_lock = threading.Lock()
_jobs: dict[str, Job] = {}


def get_job(job_id: str) -> Job | None:
    with _lock:
        return _jobs.get(job_id)


def submit_job(kind: str, fn: Callable[[], Any]) -> Job:
    job_id = uuid.uuid4().hex[:12]
    job = Job(id=job_id, kind=kind)
    with _lock:
        _jobs[job_id] = job
        # giữ tối đa 100 job gần nhất
        if len(_jobs) > 100:
            oldest = sorted(_jobs.values(), key=lambda j: j.created_at)[:20]
            for o in oldest:
                _jobs.pop(o.id, None)

    def _run():
        with _lock:
            job.status = JobStatus.RUNNING
        try:
            result = fn()
            with _lock:
                job.result = result
                job.status = JobStatus.DONE
                job.finished_at = datetime.utcnow()
        except Exception as e:
            with _lock:
                job.error = str(e) or traceback.format_exc()[-500:]
                job.status = JobStatus.ERROR
                job.finished_at = datetime.utcnow()

    threading.Thread(target=_run, name=f"job-{job_id}", daemon=True).start()
    return job


def job_to_dict(job: Job) -> dict:
    return {
        "id": job.id,
        "kind": job.kind,
        "status": job.status.value,
        "created_at": job.created_at.isoformat() + "Z",
        "finished_at": job.finished_at.isoformat() + "Z" if job.finished_at else None,
        "result": job.result,
        "error": job.error,
    }
