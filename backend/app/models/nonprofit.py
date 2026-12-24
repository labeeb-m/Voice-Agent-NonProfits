import uuid

from sqlalchemy import Boolean, Column, DateTime, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class Nonprofit(Base):
    """A non-profit's stored profile. It stays unchanged by calls in V1."""

    __tablename__ = "nonprofits"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=False)
    contact_name = Column(Text, nullable=True)
    phone = Column(Text, nullable=False)
    location = Column(Text, nullable=True)
    operational_status = Column(Boolean, nullable=True)
    needs = Column(JSONB, nullable=False, default=list)
    storage_capacity = Column(Text, nullable=True)
    receiving_hours = Column(Text, nullable=True)
    last_verified_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_attempted_at = Column(DateTime(timezone=True), nullable=True, index=True)

    calls = relationship("Call", back_populates="nonprofit", cascade="all, delete-orphan")
    queue_entry = relationship(
        "VerificationQueue",
        back_populates="nonprofit",
        uselist=False,
        cascade="all, delete-orphan",
    )
