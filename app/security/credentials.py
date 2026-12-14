import json
from cryptography.fernet import Fernet, InvalidToken
from app.core.config import settings


def get_fernet() -> Fernet:
    if not settings.fernet_key:
        raise RuntimeError("FERNET_KEY is not configured. Set it before starting the application.")
    try:
        return Fernet(settings.fernet_key.encode())
    except (ValueError, TypeError) as exc:
        raise RuntimeError("FERNET_KEY is invalid") from exc


def encrypt_dict(data: dict) -> str:
    return get_fernet().encrypt(json.dumps(data).encode()).decode()


def decrypt_dict(token: str | None) -> dict:
    if not token:
        return {}
    try:
        return json.loads(get_fernet().decrypt(token.encode()).decode())
    except (InvalidToken, ValueError, TypeError) as exc:
        raise ValueError("Unable to decrypt stored credentials; verify FERNET_KEY") from exc
