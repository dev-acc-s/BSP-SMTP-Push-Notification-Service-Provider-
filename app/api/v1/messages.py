from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload
from app.core.database import get_db
from app.models import Job, EmailMessage
from app.schemas.messages import MessageCreate, BulkMessageCreate
from app.services.messaging import queue_email

router = APIRouter(tags=["Messages"])


@router.post("/messages", status_code=202)
def send_message(payload: MessageCreate, db: Session = Depends(get_db)):
    try:
        job = queue_email(db, payload); db.commit(); db.refresh(job)
        return {"job_id": job.id, "status": job.status, "message": "Message queued for delivery"}
    except LookupError as exc: db.rollback(); raise HTTPException(404, str(exc)) from exc
    except (ValueError, RuntimeError, KeyError) as exc: db.rollback(); raise HTTPException(422, str(exc)) from exc


@router.post("/messages/bulk", status_code=202)
def send_bulk(payload: BulkMessageCreate, db: Session = Depends(get_db)):
    unique = list(dict.fromkeys(str(x) for x in payload.recipients)); jobs = []
    try:
        for recipient in unique:
            item = MessageCreate(integration_id=payload.integration_id, recipient=recipient,
                                 subject=payload.subject, body=payload.body, content_type=payload.content_type)
            jobs.append(queue_email(db, item))
        db.commit()
        return {"requested": len(payload.recipients), "unique_recipients": len(unique),
                "queued": len(jobs), "job_ids": [j.id for j in jobs]}
    except (LookupError, ValueError, RuntimeError, KeyError) as exc:
        db.rollback(); raise HTTPException(422, str(exc)) from exc


@router.get("/messages")
def list_messages(db: Session = Depends(get_db), integration_id: int | None = None,
                  recipient: str | None = None, status: str | None = None,
                  limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    stmt = select(EmailMessage, Job.status, Job.created_at).join(Job, EmailMessage.job_id == Job.id)
    count_stmt = select(func.count()).select_from(EmailMessage).join(Job, EmailMessage.job_id == Job.id)
    if integration_id is not None: stmt = stmt.where(EmailMessage.integration_id == integration_id); count_stmt = count_stmt.where(EmailMessage.integration_id == integration_id)
    if recipient: stmt = stmt.where(EmailMessage.recipient.ilike(f"%{recipient}%")); count_stmt = count_stmt.where(EmailMessage.recipient.ilike(f"%{recipient}%"))
    if status: stmt = stmt.where(Job.status == status); count_stmt = count_stmt.where(Job.status == status)
    rows = db.execute(stmt.order_by(Job.created_at.desc()).limit(limit).offset(offset)).all()
    return {"total": db.scalar(count_stmt), "limit": limit, "offset": offset,
            "items": [{"id": m.id, "job_id": m.job_id, "integration_id": m.integration_id,
                       "recipient": m.recipient, "subject": m.subject, "content_type": m.content_type,
                       "status": st, "created_at": created} for m, st, created in rows]}
