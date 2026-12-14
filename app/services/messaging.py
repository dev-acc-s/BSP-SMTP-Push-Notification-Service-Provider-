import json
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Integration, Job, EmailMessage, PushMessage, PushSubscription
from app.providers.registry import get_provider
from app.security.credentials import decrypt_dict


def _integration(db: Session, integration_id: int, expected: str):
    row = db.get(Integration, integration_id)
    if row is None: raise LookupError("Integration not found")
    if row.provider_key != expected: raise ValueError(f"Integration must use the {expected} provider")
    if not row.enabled: raise RuntimeError("Integration is disabled")
    get_provider(row.provider_key).validate(json.loads(row.config_json), decrypt_dict(row.encrypted_secrets))
    return row


def queue_email(db: Session, payload):
    integration = _integration(db, payload.integration_id, "smtp")
    if payload.idempotency_key:
        existing = db.scalar(select(Job).where(Job.idempotency_key == payload.idempotency_key))
        if existing: return existing
    job = Job(type="email", status="queued", priority=payload.priority,
              max_attempts=payload.max_attempts, scheduled_at=payload.scheduled_at or datetime.now(timezone.utc),
              idempotency_key=payload.idempotency_key)
    db.add(job); db.flush()
    db.add(EmailMessage(job_id=job.id, integration_id=integration.id, recipient=str(payload.recipient),
                        subject=payload.subject, body=payload.body, content_type=payload.content_type))
    db.flush(); return job


def queue_push(db: Session, payload):
    integration = _integration(db, payload.integration_id, "webpush")
    if payload.user_ref:
        subscriptions = db.scalars(select(PushSubscription).where(
            PushSubscription.integration_id == integration.id, PushSubscription.user_ref == payload.user_ref)).all()
        if not subscriptions: raise LookupError("No push subscriptions found for this user_ref")
        ids = [s.id for s in subscriptions]
    else:
        ids = list(dict.fromkeys(payload.subscription_ids))
        subscriptions = db.scalars(select(PushSubscription).where(
            PushSubscription.integration_id == integration.id, PushSubscription.id.in_(ids))).all()
        found = {s.id for s in subscriptions}
        missing = [sid for sid in ids if sid not in found]
        if missing: raise LookupError(f"Subscriptions not found: {missing}")
    jobs = []
    for sid in ids:
        job = Job(type="push", status="queued")
        db.add(job); db.flush()
        db.add(PushMessage(job_id=job.id, integration_id=integration.id, subscription_id=sid,
                           title=payload.title, body=payload.body, url=payload.url,
                           data_json=json.dumps(payload.data)))
        jobs.append(job)
    db.flush(); return jobs
