import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Nonprofit
from app.services import agent, simulation
from app.services.representative import Persona

router = APIRouter(prefix="/api/simulations", tags=["simulations"])


class SimulationRunIn(BaseModel):
    nonprofit_id: uuid.UUID
    persona: Persona = "cooperative"
    max_turns: int = Field(default=simulation.DEFAULT_MAX_TURNS, ge=4, le=30)


class SimulationCheckOut(BaseModel):
    name: str
    passed: bool
    detail: str


class SimulationReportOut(BaseModel):
    call_id: uuid.UUID
    nonprofit_id: uuid.UUID
    nonprofit_name: str
    persona: Persona
    status: str
    outcome: str | None
    successful: bool
    passed: bool
    checks: list[SimulationCheckOut]
    transcript: list[dict[str, Any]]
    agent_state: dict[str, Any]
    verification_result: dict[str, Any] | None
    expected_facts: dict[str, Any]
    ended_by_agent: bool


@router.post("/run", response_model=SimulationReportOut)
def run_simulation(payload: SimulationRunIn, db: Session = Depends(get_db)):
    """Run one agent-to-agent call with a simulated representative."""
    nonprofit = db.get(Nonprofit, payload.nonprofit_id)
    if not nonprofit:
        raise HTTPException(status_code=404, detail="Non-profit not found")
    try:
        return simulation.run_automated_call(
            db,
            nonprofit,
            payload.persona,
            max_turns=payload.max_turns,
        )
    except agent.AgentError as exc:
        db.rollback()
        if "OPENROUTER_API_KEY" in str(exc):
            raise HTTPException(
                status_code=503,
                detail="The language model is not configured. Set OPENROUTER_API_KEY.",
            )
        raise HTTPException(
            status_code=502,
            detail="The agent could not finish the simulated call. Try again.",
        )
    except simulation.SimulationError as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=str(exc))
