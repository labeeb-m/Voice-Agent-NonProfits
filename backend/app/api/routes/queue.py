import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Nonprofit, VerificationQueue
from app.schemas.nonprofit import NonprofitOut, VerificationQueueItem
from app.services.staleness import COOLDOWN_HOURS, is_cooling_down

router = APIRouter(prefix="/api/queue", tags=["queue"])


class QueueAdd(BaseModel):
    nonprofit_id: uuid.UUID


def to_queue_item(nonprofit: Nonprofit, now: datetime, in_queue: bool) -> VerificationQueueItem:
    cooling_down = is_cooling_down(nonprofit, now)
    available_at = (
        nonprofit.last_attempted_at + timedelta(hours=COOLDOWN_HOURS)
        if cooling_down and nonprofit.last_attempted_at
        else None
    )
    return VerificationQueueItem(
        **NonprofitOut.model_validate(nonprofit).model_dump(),
        cooling_down=cooling_down,
        available_at=available_at,
        in_queue=in_queue,
    )


@router.get("", response_model=list[VerificationQueueItem])
def list_queue(db: Session = Depends(get_db)):
    """Return non-profits the admin added to the verification queue."""
    rows = (
        db.query(VerificationQueue)
        .join(Nonprofit)
        .order_by(VerificationQueue.added_at.asc())
        .all()
    )
    now = datetime.now(timezone.utc)
    return [to_queue_item(row.nonprofit, now, in_queue=True) for row in rows]


@router.post("", response_model=VerificationQueueItem, status_code=201)
def add_to_queue(payload: QueueAdd, db: Session = Depends(get_db)):
    """Add one non-profit to the verification queue."""
    nonprofit_id = payload.nonprofit_id
    nonprofit = db.get(Nonprofit, nonprofit_id)
    if not nonprofit:
        raise HTTPException(status_code=404, detail="Non-profit not found")

    existing = (
        db.query(VerificationQueue)
        .filter(VerificationQueue.nonprofit_id == nonprofit_id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Already in the verification queue")

    db.add(VerificationQueue(nonprofit_id=nonprofit_id))
    db.commit()
    return to_queue_item(nonprofit, datetime.now(timezone.utc), in_queue=True)
