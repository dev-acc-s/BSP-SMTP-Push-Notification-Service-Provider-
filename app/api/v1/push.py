import base64, hashlib, json
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from app.core.database import get_db
from app.models import Integration, PushSubscription
from app.schemas.messages import PushSubscriptionCreate, PushMessageCreate
from app.security.credentials import encrypt_dict, decrypt_dict
from app.services.messaging import queue_push

router = APIRouter(prefix="/push", tags=["Web Push"])


def _endpoint_hash(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode()).hexdigest()


@router.post("/vapid-keypair")
def generate_vapid_keypair():
    private = ec.generate_private_key(ec.SECP256R1())
    private_value = private.private_numbers().private_value.to_bytes(32, "big")
    public = private.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"public_key": base64.urlsafe_b64encode(public).rstrip(b"=").decode(),
            "private_key": base64.urlsafe_b64encode(private_value).rstrip(b"=").decode(),
            "warning": "Store the private key securely. It is returned only once."}


@router.get("/integrations/{integration_id}/public-key")
def public_key(integration_id: int, db: Session = Depends(get_db)):
    row = db.get(Integration, integration_id)
    if not row or row.provider_key != "webpush": raise HTTPException(404, "Web Push integration not found")
    return {"public_key": json.loads(row.config_json).get("vapid_public_key")}


@router.post("/subscriptions", status_code=201)
def register_subscription(payload: PushSubscriptionCreate, db: Session = Depends(get_db)):
    integration = db.get(Integration, payload.integration_id)
    if not integration or integration.provider_key != "webpush": raise HTTPException(404, "Web Push integration not found")
    endpoint = payload.subscription.endpoint
    if urlparse(endpoint).scheme != "https": raise HTTPException(422, "Push subscription endpoint must use HTTPS")
    keys = payload.subscription.keys
    if not keys.get("p256dh") or not keys.get("auth"): raise HTTPException(422, "Subscription requires p256dh and auth keys")
    digest = _endpoint_hash(endpoint)
    row = db.scalar(select(PushSubscription).where(PushSubscription.endpoint_hash == digest))
    encrypted = encrypt_dict({"endpoint": endpoint, "p256dh": keys["p256dh"], "auth": keys["auth"]})
    if row:
        if row.integration_id != integration.id: raise HTTPException(409, "Endpoint is already registered to another integration")
        row.encrypted_subscription = encrypted; row.user_ref = payload.user_ref; row.device_name = payload.device_name
    else:
        row = PushSubscription(integration_id=integration.id, endpoint_hash=digest,
                               encrypted_subscription=encrypted, user_ref=payload.user_ref, device_name=payload.device_name)
        db.add(row)
    db.commit(); db.refresh(row)
    return {"id": row.id, "integration_id": row.integration_id, "user_ref": row.user_ref,
            "device_name": row.device_name, "created_at": row.created_at}


@router.get("/subscriptions")
def list_subscriptions(integration_id: int, user_ref: str | None = None,
                       limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                       db: Session = Depends(get_db)):
    stmt = select(PushSubscription).where(PushSubscription.integration_id == integration_id)
    if user_ref: stmt = stmt.where(PushSubscription.user_ref == user_ref)
    rows = db.scalars(stmt.order_by(PushSubscription.id).limit(limit).offset(offset)).all()
    return [{"id": r.id, "integration_id": r.integration_id, "user_ref": r.user_ref,
             "device_name": r.device_name, "created_at": r.created_at} for r in rows]


@router.delete("/subscriptions/{subscription_id}", status_code=204)
def delete_subscription(subscription_id: int, db: Session = Depends(get_db)):
    row = db.get(PushSubscription, subscription_id)
    if not row: raise HTTPException(404, "Subscription not found")
    db.delete(row); db.commit(); return Response(status_code=204)


@router.post("/messages", status_code=202)
def send_push(payload: PushMessageCreate, db: Session = Depends(get_db)):
    try:
        jobs = queue_push(db, payload); db.commit()
        return {"queued": len(jobs), "job_ids": [j.id for j in jobs]}
    except LookupError as exc: db.rollback(); raise HTTPException(404, str(exc)) from exc
    except (ValueError, RuntimeError, KeyError) as exc: db.rollback(); raise HTTPException(422, str(exc)) from exc
