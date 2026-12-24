import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class NonprofitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    contact_name: str | None
    phone: str
    location: str | None
    operational_status: bool | None
    needs: list[Any]
    storage_capacity: str | None
    receiving_hours: str | None
    last_verified_at: datetime | None
    last_attempted_at: datetime | None


class VerificationQueueItem(NonprofitOut):
    """A stale profile in the queue, even while its cooldown runs."""

    cooling_down: bool
    available_at: datetime | None
