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


class CallMessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class CallMessageOut(BaseModel):
    reply: str
    state: dict[str, Any]
    complete: bool
    transcript: list[Any]
    call_ended: bool = False
    outcome: CallOutcome | None = None


class CallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nonprofit_id: uuid.UUID
    started_at: datetime | None
    ended_at: datetime | None
    status: CallStatus
    outcome: CallOutcome | None
    transcript: list[Any]
    agent_state: dict[str, Any] | None = None
