
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root directory
BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Smtp Push Notification Service Provider"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    debug: bool = False

    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./communication_gateway.db"

    fernet_key: str = ""
    api_key: str = ""

    worker_poll_interval: float = 2
    worker_max_attempts: int = 5
    worker_id: str = "local-worker"

    log_level: str = "INFO"


settings = Settings()
