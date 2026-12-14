import json
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models import Integration, PushMessage, PushSubscription, Job
from app.providers.registry import get_provider, list_providers
from app.schemas.integrations import IntegrationCreate, IntegrationUpdate, IntegrationOut, ProviderOut
from app.security.credentials import decrypt_dict
from app.services.integrations import serialize, create_integration, update_integration

router = APIRouter(tags=["Integrations"])


@router.get("/providers", response_model=list[ProviderOut])
def supported_providers():
    return [ProviderOut(key=p.key, title=p.title, fields=p.config_fields + [{"name": s, "type": "secret", "required": s in p.required_secret_fields} for s in p.secret_fields]) for p in list_providers()]


@router.post("/integrations", response_model=IntegrationOut, status_code=201)
def create(payload: IntegrationCreate, db: Session = Depends(get_db)):
    try:
        row = create_integration(db, payload); db.commit(); db.refresh(row); return serialize(row)
    except KeyError as exc: db.rollback(); raise HTTPException(400, str(exc)) from exc
    except ValueError as exc: db.rollback(); raise HTTPException(422, str(exc)) from exc
    except IntegrityError as exc: db.rollback(); raise HTTPException(409, "An integration with this provider and name already exists") from exc


@router.get("/integrations", response_model=list[IntegrationOut])
def list_all(db: Session = Depends(get_db)):
    return [serialize(x) for x in db.scalars(select(Integration).order_by(Integration.id)).all()]


@router.get("/integrations/{integration_id}", response_model=IntegrationOut)
def get_one(integration_id: int, db: Session = Depends(get_db)):
    row = db.get(Integration, integration_id)
    if not row: raise HTTPException(404, "Integration not found")
    return serialize(row)


@router.patch("/integrations/{integration_id}", response_model=IntegrationOut)
def update(integration_id: int, payload: IntegrationUpdate, db: Session = Depends(get_db)):
    row = db.get(Integration, integration_id)
    if not row: raise HTTPException(404, "Integration not found")
    try:
        update_integration(db, row, payload); db.commit(); db.refresh(row); return serialize(row)
    except (ValueError, KeyError) as exc: db.rollback(); raise HTTPException(422, str(exc)) from exc


@router.delete("/integrations/{integration_id}", status_code=204)
def delete(integration_id: int, db: Session = Depends(get_db)):
    row = db.get(Integration, integration_id)
    if not row: raise HTTPException(404, "Integration not found")
    # Preserve delivery history and avoid cascading away queued work.
    has_email = bool(row.email_messages)
    has_push = db.scalar(select(PushMessage.id).where(PushMessage.integration_id == integration_id).limit(1)) is not None
    has_subscriptions = db.scalar(select(PushSubscription.id).where(PushSubscription.integration_id == integration_id).limit(1)) is not None
    if has_email or has_push or has_subscriptions:
        raise HTTPException(409, "Integration has message or subscription history; disable it instead")
    db.delete(row); db.commit(); return Response(status_code=204)


@router.post("/integrations/{integration_id}/test")
def test(integration_id: int, db: Session = Depends(get_db)):
    row = db.get(Integration, integration_id)
    if not row: raise HTTPException(404, "Integration not found")
    try: return get_provider(row.provider_key).test_connection(json.loads(row.config_json), decrypt_dict(row.encrypted_secrets))
    except (ValueError, KeyError) as exc: raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        import logging

        logging.exception("SMTP integration test failed")

        raise HTTPException(
            status_code=502,
            detail=f"{type(exc).__name__}: {exc}"
        ) from exc


@router.post("/integrations/{integration_id}/enable", response_model=IntegrationOut)
def enable(integration_id: int, db: Session = Depends(get_db)):
    row = db.get(Integration, integration_id)
    if not row: raise HTTPException(404, "Integration not found")
    row.enabled = True; db.commit(); db.refresh(row); return serialize(row)


@router.post("/integrations/{integration_id}/disable", response_model=IntegrationOut)
def disable(integration_id: int, db: Session = Depends(get_db)):
    row = db.get(Integration, integration_id)
    if not row: raise HTTPException(404, "Integration not found")
    row.enabled = False; db.commit(); db.refresh(row); return serialize(row)
