from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.core.database import get_db
from app.models import Job
from app.schemas.jobs import JobOut, BulkRetryRequest

router = APIRouter(tags=["Jobs"])


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(status: str | None = None, job_type: str | None = None,
              limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
              db: Session = Depends(get_db)):
    stmt = select(Job).options(selectinload(Job.attempts_history)).order_by(Job.created_at.desc())
    if status: stmt = stmt.where(Job.status == status)
    if job_type: stmt = stmt.where(Job.type == job_type)
    return db.scalars(stmt.limit(limit).offset(offset)).all()


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.scalar(select(Job).options(selectinload(Job.attempts_history)).where(Job.id == job_id))
    if not job: raise HTTPException(404, "Job not found")
    return job


@router.post("/jobs/{job_id}/retry", response_model=JobOut)
def retry_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job: raise HTTPException(404, "Job not found")
    if job.status == "processing": raise HTTPException(409, "Cannot retry a processing job")
    if job.status != "failed": raise HTTPException(409, "Only failed jobs can be retried")
    job.status = "queued"; job.attempts = 0; job.scheduled_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    db.commit(); db.refresh(job); return job


@router.post("/jobs/retry-bulk")
def retry_bulk(payload: BulkRetryRequest, db: Session = Depends(get_db)):
    rows = db.scalars(select(Job).where(Job.id.in_(payload.job_ids))).all(); found = {r.id for r in rows}
    requeued = []
    for row in rows:
        if row.status == "failed":
            row.status = "queued"; row.attempts = 0; requeued.append(row.id)
    db.commit()
    return {"requested": len(payload.job_ids), "requeued": len(requeued),
            "skipped": len(payload.job_ids) - len(requeued), "requeued_ids": requeued,
            "skipped_ids": [i for i in payload.job_ids if i not in requeued]}


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job: raise HTTPException(404, "Job not found")
    if job.status == "processing": raise HTTPException(409, "Cannot delete a processing job")
    db.delete(job); db.commit()
