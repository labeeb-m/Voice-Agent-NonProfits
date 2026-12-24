from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Nonprofit
from app.schemas.nonprofit import NonprofitOut, VerificationQueueItem
from app.services.staleness import (
    COOLDOWN_HOURS,
    get_recent_nonprofits,
    get_stale_nonprofits,
    is_cooling_down,
)

router = APIRouter(prefix="/api/nonprofits", tags=["nonprofits"])


@router.get("", response_model=list[NonprofitOut])
def list_nonprofits(db: Session = Depends(get_db)):
    """Return all non-profits, most stale first."""
    return (
        db.query(Nonprofit)
        .order_by(Nonprofit.last_verified_at.asc().nullsfirst())
        .all()
    )


@router.get("/stale", response_model=list[VerificationQueueItem])
def list_stale_nonprofits(db: Session = Depends(get_db)):
    """Return stale non-profits, including rows that are cooling down."""
    now = datetime.now(timezone.utc)
    items = []
    for nonprofit in get_stale_nonprofits(db, now):
        cooling_down = is_cooling_down(nonprofit, now)
        available_at = (
            nonprofit.last_attempted_at + timedelta(hours=COOLDOWN_HOURS)
            if cooling_down and nonprofit.last_attempted_at
            else None
        )
        items.append(
            VerificationQueueItem(
                **NonprofitOut.model_validate(nonprofit).model_dump(),
                cooling_down=cooling_down,
                available_at=available_at,
            )
        )
    return items


@router.get("/recent", response_model=list[NonprofitOut])
def list_recent_nonprofits(db: Session = Depends(get_db)):
    """Return non-profits verified within the last 90 days, newest first."""
    return get_recent_nonprofits(db)
