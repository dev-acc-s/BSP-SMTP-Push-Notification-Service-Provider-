from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, EmailStr, Field, model_validator


class MessageCreate(BaseModel):
    integration_id: int = Field(ge=1)
    recipient: EmailStr
    subject: str = Field(min_length=1, max_length=998)
    body: str = Field(min_length=1)
    content_type: Literal["text", "html"] = "text"
    priority: int = Field(default=0, ge=-10, le=10)
    max_attempts: int = Field(default=5, ge=1, le=20)
    scheduled_at: datetime | None = None
    idempotency_key: str | None = Field(default=None, max_length=150)


class BulkMessageCreate(BaseModel):
    integration_id: int = Field(ge=1)
    recipients: list[EmailStr] = Field(min_length=1, max_length=500)
    subject: str = Field(min_length=1, max_length=998)
    body: str = Field(min_length=1)
    content_type: Literal["text", "html"] = "text"


class PushSubscriptionPayload(BaseModel):
    endpoint: str = Field(min_length=20, max_length=4096)
    keys: dict[str, str]


class PushSubscriptionCreate(BaseModel):
    integration_id: int = Field(ge=1)
    user_ref: str | None = Field(default=None, max_length=160)
    device_name: str | None = Field(default=None, max_length=160)
    subscription: PushSubscriptionPayload


class PushMessageCreate(BaseModel):
    integration_id: int = Field(ge=1)
    subscription_ids: list[int] = Field(default_factory=list, max_length=500)
    user_ref: str | None = Field(default=None, max_length=160)
    title: str = Field(min_length=1, max_length=180)
    body: str = Field(min_length=1, max_length=4000)
    url: str | None = Field(default=None, max_length=2048)
    data: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def exactly_one_selector(self):
        if bool(self.subscription_ids) == bool(self.user_ref):
            raise ValueError("Provide exactly one of subscription_ids or user_ref")
        return self
