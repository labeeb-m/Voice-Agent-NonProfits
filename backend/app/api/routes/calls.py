from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Call, CallOutcome, CallStatus, Nonprofit
from app.schemas.call import (
    CallCreate,
    CallEnd,
    CallMessageIn,
    CallMessageOut,
    CallOut,
)
from app.services import agent
from app.services.staleness import COOLDOWN_HOURS
from app.services.tools import VerificationToolbox, upsert_verification_result

router = APIRouter(prefix="/api/calls", tags=["calls"])


def _agent_http_error(exc: agent.AgentError, action: str) -> HTTPException:
    if "OPENROUTER_API_KEY" in str(exc):
        return HTTPException(
            status_code=503,
            detail="The language model is not configured. Set OPENROUTER_API_KEY.",
        )
    return HTTPException(
        status_code=502,
        detail=f"The agent could not {action}. Try again.",
    )


@router.post("", response_model=CallOut, status_code=201)
def start_call(payload: CallCreate, db: Session = Depends(get_db)):
    """Start a verification call and let the agent speak first."""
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
        agent_state=agent.initial_state(),
    )
    nonprofit.last_attempted_at = now
    db.add(call)
    db.flush()

    toolbox = VerificationToolbox(db, call)
    try:
        opening = agent.start_conversation(call.agent_state, toolbox.execute)
    except agent.AgentError as exc:
        db.rollback()
        raise _agent_http_error(exc, "start the call")

    call.transcript = [*call.transcript, {"role": "agent", "text": opening}]
    db.commit()
    db.refresh(call)
    return call


@router.post("/{call_id}/messages", response_model=CallMessageOut)
def send_message(call_id: str, payload: CallMessageIn, db: Session = Depends(get_db)):
    """Send the contact's reply and get the next agent line and checklist."""
    call = db.get(Call, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    if call.status != CallStatus.in_progress:
        raise HTTPException(status_code=409, detail="Call is already finished")

    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Message is empty")

    transcript = list(call.transcript or [])
    new_transcript = [*transcript, {"role": "contact", "text": text}]
    state = call.agent_state or agent.initial_state()
    toolbox = VerificationToolbox(db, call)

    try:
        reply = agent.respond(new_transcript, state, toolbox.execute)
    except agent.AgentError as exc:
        db.rollback()
        raise _agent_http_error(exc, "reply")

    call.transcript = [*new_transcript, {"role": "agent", "text": reply}]
    if call.agent_state is None:
        call.agent_state = state
    db.commit()
    db.refresh(call)

    current_state = call.agent_state or state
    return CallMessageOut(
        reply=reply,
        state=current_state,
        complete=bool(current_state.get("complete")),
        transcript=call.transcript,
        call_ended=call.status != CallStatus.in_progress,
        outcome=call.outcome,
    )


@router.post("/{call_id}/end", response_model=CallOut)
def end_call(call_id: str, payload: CallEnd, db: Session = Depends(get_db)):
    """End a call and save its outcome, transcript, and learned data."""
    call = db.get(Call, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    if call.status != CallStatus.in_progress:
        raise HTTPException(status_code=409, detail="Call is already finished")

    call.ended_at = datetime.now(timezone.utc)
    call.outcome = payload.outcome
    if not call.transcript and payload.transcript:
        call.transcript = payload.transcript
    call.status = (
        CallStatus.failed if payload.outcome == CallOutcome.failed else CallStatus.ended
    )

    upsert_verification_result(db, call)
    db.commit()
    db.refresh(call)
    return call
