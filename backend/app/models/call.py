import enum
import uuid

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class CallStatus(str, enum.Enum):
    queued = "queued"
    in_progress = "in_progress"
    ended = "ended"
    failed = "failed"


class CallOutcome(str, enum.Enum):
    completed = "completed"
    wrong_person = "wrong_person"
    callback_requested = "callback_requested"
    voicemail = "voicemail"
    refused = "refused"
    failed = "failed"


class Call(Base):
    """One verification attempt for a non-profit."""

    __tablename__ = "calls"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nonprofit_id = Column(
        UUID(as_uuid=True),
        ForeignKey("nonprofits.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    started_at = Column(DateTime(timezone=True), nullable=True, index=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(
        Enum(CallStatus, name="call_status"),
        nullable=False,
        default=CallStatus.queued,
    )
    outcome = Column(Enum(CallOutcome, name="call_outcome"), nullable=True)
    transcript = Column(JSONB, nullable=False, default=list)
    agent_state = Column(JSONB, nullable=True)
    token_usage = Column(JSONB, nullable=True)

    nonprofit = relationship("Nonprofit", back_populates="calls")
    verification_result = relationship(
        "VerificationResult",
        back_populates="call",
        uselist=False,
        cascade="all, delete-orphan",
    )
