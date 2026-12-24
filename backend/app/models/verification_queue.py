import uuid

from sqlalchemy import Column, DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class VerificationQueue(Base):
    """Non-profits the admin chose to call next."""

    __tablename__ = "verification_queue"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nonprofit_id = Column(
        UUID(as_uuid=True),
        ForeignKey("nonprofits.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    added_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    nonprofit = relationship("Nonprofit", back_populates="queue_entry")
