import uuid

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Text, false, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class VerificationResult(Base):
    """What the agent learned on a call. Kept apart from the stored profile."""

    __tablename__ = "verification_results"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    call_id = Column(
        UUID(as_uuid=True),
        ForeignKey("calls.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    collected_data = Column(JSONB, nullable=False, default=dict)
    field_evidence = Column(JSONB, nullable=False, default=dict)
    confidence = Column(JSONB, nullable=False, default=dict)
    outcome = Column(Text, nullable=True)
    successful = Column(Boolean, nullable=False, default=False, server_default=false())
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    call = relationship("Call", back_populates="verification_result")
