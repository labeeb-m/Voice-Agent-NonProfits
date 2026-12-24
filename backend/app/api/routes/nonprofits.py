from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Nonprofit
from app.schemas.nonprofit import NonprofitOut
from app.services.staleness import get_stale_nonprofits

router = APIRouter(prefix="/api/nonprofits", tags=["nonprofits"])


@router.get("", response_model=list[NonprofitOut])
def list_nonprofits(db: Session = Depends(get_db)):
    """Return all non-profits, most stale first."""
    return (
        db.query(Nonprofit)
        .order_by(Nonprofit.last_verified_at.asc().nullsfirst())
        .all()
    )


@router.get("/stale", response_model=list[NonprofitOut])
def list_stale_nonprofits(db: Session = Depends(get_db)):
    """Return non-profits that need a verification call now."""
    return get_stale_nonprofits(db)
