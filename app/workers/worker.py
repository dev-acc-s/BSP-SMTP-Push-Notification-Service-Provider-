import json, logging, time
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update, func
from sqlalchemy.orm import joinedload
from app.core.config import settings
from app.core.database import SessionLocal
from app.models import Job, JobAttempt, EmailMessage, Integration, PushMessage, PushSubscription
from app.providers.registry import get_provider
from app.security.credentials import decrypt_dict

logger = logging.getLogger("communication_gateway.worker")


def utc_now(): return datetime.now(timezone.utc)


def process_one_job(db) -> bool:
    job = db.execute(select(Job).where(Job.status == "queued", Job.scheduled_at <= utc_now(),
        Job.attempts < Job.max_attempts).order_by(Job.priority.desc(), Job.scheduled_at.asc())
        .with_for_update(skip_locked=True).limit(1)).scalar_one_or_none()
    if job is None: return False
    previous_attempts = db.scalar(select(func.max(JobAttempt.attempt_number)).where(JobAttempt.job_id == job.id)) or 0
    job.status = "processing"; job.locked_at = utc_now(); job.locked_by = settings.worker_id; job.attempts += 1
    # attempt_number is lifetime-monotonic; job.attempts may reset on manual retry.
    attempt = JobAttempt(job_id=job.id, attempt_number=previous_attempts + 1, status="started")
    db.add(attempt); db.commit()
    job_id, attempt_id = job.id, attempt.id
    try:
        job = db.execute(select(Job).options(
            joinedload(Job.email_message).joinedload(EmailMessage.integration),
            joinedload(Job.push_message).joinedload(PushMessage.subscription)
        ).where(Job.id == job_id)).unique().scalar_one()
        if job.type == "email":
            message = job.email_message
            if message is None or message.integration is None: raise LookupError("Email message or integration is missing")
            integration = message.integration
            if not integration.enabled: raise RuntimeError("Integration is disabled")
            result = get_provider(integration.provider_key).send(json.loads(integration.config_json),
                decrypt_dict(integration.encrypted_secrets), message.recipient, message.subject, message.body, message.content_type)
        elif job.type == "push":
            message = job.push_message
            if message is None or message.subscription is None: raise LookupError("Push message or subscription is missing")
            integration = db.get(Integration, message.integration_id)
            if integration is None or not integration.enabled: raise RuntimeError("Push integration is missing or disabled")
            sub = decrypt_dict(message.subscription.encrypted_subscription)
            payload = {"title": message.title, "body": message.body, "url": message.url, "data": json.loads(message.data_json or "{}")}
            result = get_provider(integration.provider_key).send(json.loads(integration.config_json),
                decrypt_dict(integration.encrypted_secrets), json.dumps({"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}}),
                message.title, json.dumps(payload), "application/json")
        else: raise ValueError(f"Unsupported job type: {job.type}")
        job.status = "completed"; attempt.status = "succeeded"; attempt.provider_response = json.dumps(result)[:4000]
    except Exception as exc:
        db.rollback(); job = db.get(Job, job_id); attempt = db.get(JobAttempt, attempt_id)
        if job is None or attempt is None: logger.exception("Could not recover failed job %s", job_id); return True
        attempt.status = "failed"; attempt.error_message = str(exc)[:4000]
        provider_status = getattr(getattr(exc, "response", None), "status_code", None)
        if job.type == "push" and provider_status in (404, 410):
            push = db.scalar(select(PushMessage).where(PushMessage.job_id == job.id))
            if push and push.subscription_id:
                sub_id = push.subscription_id
                db.execute(update(PushMessage).where(PushMessage.subscription_id == sub_id).values(subscription_id=None))
                sub = db.get(PushSubscription, sub_id)
                if sub: db.delete(sub)
            job.status = "failed"
        elif job.attempts < job.max_attempts:
            job.status = "queued"; job.scheduled_at = utc_now() + timedelta(seconds=min(3600, 30 * (2 ** (job.attempts - 1))))
            logger.warning("Job %s scheduled for retry: %s", job_id, exc)
        else: job.status = "failed"
    finally:
        if job is not None: job.locked_at = None; job.locked_by = None
        if attempt is not None: attempt.finished_at = utc_now()
        db.commit()
    return True


def run_worker():
    logging.basicConfig(level=settings.log_level.upper())
    logger.info("Worker %s started", settings.worker_id)
    while True:
        with SessionLocal() as db:
            try:
                processed = process_one_job(db)
            except Exception:
                db.rollback(); logger.exception("Worker iteration failed"); processed = True
        if not processed: time.sleep(settings.worker_poll_interval)


if __name__ == "__main__": run_worker()
