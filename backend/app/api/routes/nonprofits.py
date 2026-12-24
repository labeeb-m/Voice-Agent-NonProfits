from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Nonprofit, VerificationQueue
from app.schemas.nonprofit import NonprofitOut, VerificationQueueItem
from app.services.staleness import get_recent_nonprofits, get_stale_nonprofits

from app.api.routes.queue import to_queue_item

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
    """Return non-profits flagged stale by the detection rule."""
    now = datetime.now(timezone.utc)
    queued_ids = {
        row[0] for row in db.query(VerificationQueue.nonprofit_id).all()
    }
    return [
        to_queue_item(nonprofit, now, nonprofit.id in queued_ids)
        for nonprofit in get_stale_nonprofits(db, now)
    ]


@router.get("/recent", response_model=list[NonprofitOut])
def list_recent_nonprofits(db: Session = Depends(get_db)):
    """Return non-profits verified within the last 90 days, newest first."""
    return get_recent_nonprofits(db)
