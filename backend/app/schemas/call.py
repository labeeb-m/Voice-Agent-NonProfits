import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.call import CallOutcome, CallStatus


class CallCreate(BaseModel):
    nonprofit_id: uuid.UUID


class CallEnd(BaseModel):
    outcome: CallOutcome = CallOutcome.completed
    transcript: list[dict[str, Any]] = Field(default_factory=list)


class CallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nonprofit_id: uuid.UUID
    started_at: datetime | None
    ended_at: datetime | None
    status: CallStatus
    outcome: CallOutcome | None
    transcript: list[Any]
