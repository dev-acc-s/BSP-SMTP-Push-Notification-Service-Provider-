from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class JobAttemptOut(BaseModel):
    id: int
    attempt_number: int
    status: str
    started_at: datetime
    finished_at: datetime | None
    error_message: str | None
    model_config = ConfigDict(from_attributes=True)


class JobOut(BaseModel):
    id: int
    type: str
    status: str
    priority: int
    attempts: int
    max_attempts: int
    scheduled_at: datetime
    created_at: datetime
    updated_at: datetime
    attempts_history: list[JobAttemptOut]
    model_config = ConfigDict(from_attributes=True)


class BulkRetryRequest(BaseModel):
    job_ids: list[int] = Field(min_length=1, max_length=100)
