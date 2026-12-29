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
    token_usage: dict[str, Any] | None = None


class TokenCostOut(BaseModel):
    input_tokens: int
    output_tokens: int
    total_tokens: int
    llm_calls: int
    model: str | None = None
    input_usd_per_million: float
    output_usd_per_million: float
    estimated_usd: float


class FieldResultOut(BaseModel):
    field: str
    label: str
    status: str
    display_status: str
    on_file: str | None
    heard: str
    changed: bool
    quote: str | None


class FieldCountsOut(BaseModel):
    confirmed: int = 0
    changed: int = 0
    unknown: int = 0
    unconfirmed: int = 0


class CallResultOut(BaseModel):
    call_id: uuid.UUID
    nonprofit_id: uuid.UUID
    nonprofit_name: str
    status: str
    outcome: str | None
    outcome_label: str
    successful: bool
    started_at: datetime | None
    ended_at: datetime | None
    requires_human_review: bool
    review_note: str | None
    profile_modified: bool
    fields: list[FieldResultOut]
    counts: FieldCountsOut
    cost: TokenCostOut | None
    transcript: list[dict[str, Any]]


class CallSummaryOut(BaseModel):
    call_id: uuid.UUID
    nonprofit_id: uuid.UUID
    nonprofit_name: str
    status: str
    outcome: str | None
    outcome_label: str
    successful: bool
    started_at: datetime | None
    ended_at: datetime | None
    requires_human_review: bool
    counts: FieldCountsOut
    cost: TokenCostOut | None
