import json
from sqlalchemy.orm import Session
from app.models import Integration
from app.providers.registry import get_provider
from app.security.credentials import encrypt_dict, decrypt_dict


def serialize(row: Integration) -> dict:
    return {"id": row.id, "name": row.name, "provider_key": row.provider_key,
            "config": json.loads(row.config_json), "enabled": row.enabled,
            "secret_fields_configured": bool(row.encrypted_secrets),
            "created_at": row.created_at, "updated_at": row.updated_at}


def create_integration(db: Session, payload):
    provider = get_provider(payload.provider_key)
    provider.validate(payload.config, payload.secrets)
    row = Integration(name=payload.name.strip(), provider_key=provider.key,
                      config_json=json.dumps(payload.config), encrypted_secrets=encrypt_dict(payload.secrets),
                      enabled=payload.enabled)
    db.add(row); db.flush(); return row


def update_integration(db: Session, row: Integration, payload):
    data = payload.model_dump(exclude_unset=True)
    if data.get("name") is not None: row.name = data["name"].strip()
    if data.get("config") is not None: row.config_json = json.dumps(data["config"])
    if data.get("secrets") is not None:
        secrets = decrypt_dict(row.encrypted_secrets); secrets.update(data["secrets"])
        row.encrypted_secrets = encrypt_dict(secrets)
    if data.get("enabled") is not None: row.enabled = data["enabled"]
    get_provider(row.provider_key).validate(json.loads(row.config_json), decrypt_dict(row.encrypted_secrets))
    db.flush(); return row
