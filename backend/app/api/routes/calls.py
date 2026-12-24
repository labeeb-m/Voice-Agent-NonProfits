from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Call, CallOutcome, CallStatus, Nonprofit
from app.schemas.call import CallCreate, CallEnd, CallOut
from app.services.staleness import COOLDOWN_HOURS

router = APIRouter(prefix="/api/calls", tags=["calls"])


@router.post("", response_model=CallOut, status_code=201)
def start_call(payload: CallCreate, db: Session = Depends(get_db)):
    """Start a simulated verification call for one non-profit."""
    nonprofit = db.get(Nonprofit, payload.nonprofit_id)
    if not nonprofit:
        raise HTTPException(status_code=404, detail="Non-profit not found")

    now = datetime.now(timezone.utc)
    if (
        nonprofit.last_attempted_at is not None
        and nonprofit.last_attempted_at > now - timedelta(hours=COOLDOWN_HOURS)
    ):
        raise HTTPException(
            status_code=409,
            detail="This non-profit was called less than 24 hours ago.",
        )

    call = Call(
        nonprofit_id=nonprofit.id,
        started_at=now,
        status=CallStatus.in_progress,
        transcript=[],
    )
    nonprofit.last_attempted_at = now
    db.add(call)
    db.commit()
    db.refresh(call)
    return call


@router.post("/{call_id}/end", response_model=CallOut)
def end_call(call_id: str, payload: CallEnd, db: Session = Depends(get_db)):
    """End a simulated call and save its outcome and transcript."""
    call = db.get(Call, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    if call.status != CallStatus.in_progress:
        raise HTTPException(status_code=409, detail="Call is already finished")

    call.ended_at = datetime.now(timezone.utc)
    call.outcome = payload.outcome
    call.transcript = payload.transcript
    call.status = (
        CallStatus.failed if payload.outcome == CallOutcome.failed else CallStatus.ended
    )
    db.commit()
    db.refresh(call)
    return call
