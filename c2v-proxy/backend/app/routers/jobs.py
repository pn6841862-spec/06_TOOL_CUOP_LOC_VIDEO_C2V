"""Job status API — theo dõi start/rotate async."""

from fastapi import APIRouter, HTTPException

from app.api_jobs import get_job, job_to_dict
from app.schemas import JobOut

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobOut)
def get_job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job_to_dict(job)
