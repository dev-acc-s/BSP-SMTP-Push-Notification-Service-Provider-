from cryptography.fernet import Fernet
from app.core.config import settings
from app.security.credentials import encrypt_dict, decrypt_dict


def test_encrypt_decrypt_roundtrip(monkeypatch):
    monkeypatch.setattr(settings, "fernet_key", Fernet.generate_key().decode())
    payload = {"smtp_password": "not-a-real-password"}
    encrypted = encrypt_dict(payload)
    assert payload["smtp_password"] not in encrypted
    assert decrypt_dict(encrypted) == payload
