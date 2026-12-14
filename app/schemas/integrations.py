from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class IntegrationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    provider_key: str = Field(min_length=1, max_length=50)
    config: dict[str, Any] = Field(default_factory=dict)
    secrets: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = False


class IntegrationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    config: dict[str, Any] | None = None
    secrets: dict[str, Any] | None = None
    enabled: bool | None = None


class IntegrationOut(BaseModel):
    id: int
    name: str
    provider_key: str
    config: dict[str, Any]
    enabled: bool
    secret_fields_configured: bool
    created_at: datetime
    updated_at: datetime


class ProviderOut(BaseModel):
    key: str
    title: str
    fields: list[dict[str, Any]]
    model_config = ConfigDict(from_attributes=True)
