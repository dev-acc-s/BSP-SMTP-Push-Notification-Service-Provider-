from fastapi.testclient import TestClient
from cryptography.fernet import Fernet
from app.core.config import settings
from app.main import app
from app.core.database import Base, engine


def test_health():
    assert TestClient(app).get("/health/live").json() == {"status": "ok"}


def test_provider_catalog(monkeypatch):
    monkeypatch.setattr(settings, "fernet_key", Fernet.generate_key().decode())
    response = TestClient(app).get("/api/v1/providers")
    assert response.status_code == 200
    assert {item["key"] for item in response.json()} == {"smtp", "webpush"}


def test_api_key_protects_api_routes(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "test-service-key")
    client = TestClient(app)
    assert client.get("/api/v1/providers").status_code == 401
    response = client.get("/api/v1/providers", headers={"X-API-Key": "test-service-key"})
    assert response.status_code == 200
    monkeypatch.setattr(settings, "api_key", "")
