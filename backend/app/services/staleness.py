"""Find non-profits whose stored data is stale and ready to verify."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Nonprofit

# A profile is stale when it was last verified this many days ago or more.
STALE_DAYS = 90

# Do not call the same non-profit again within this many hours.
COOLDOWN_HOURS = 24


def get_stale_nonprofits(db: Session, now: datetime | None = None) -> list[Nonprofit]:
    """Return non-profits that need verification, most stale first.

    A non-profit is included when:
    - last_verified_at is null, or last_verified_at is at or before the cutoff.
    - last_attempted_at is null, or at or before the cooldown cutoff.

    Non-profits never verified come first, then the oldest verified ones.
    """
    now = now or datetime.now(timezone.utc)
    stale_cutoff = now - timedelta(days=STALE_DAYS)
    cooldown_cutoff = now - timedelta(hours=COOLDOWN_HOURS)

    return (
        db.query(Nonprofit)
        .filter(
            or_(
                Nonprofit.last_verified_at.is_(None),
                Nonprofit.last_verified_at <= stale_cutoff,
            ),
            or_(
                Nonprofit.last_attempted_at.is_(None),
                Nonprofit.last_attempted_at <= cooldown_cutoff,
            ),
        )
        .order_by(
            Nonprofit.last_verified_at.asc().nullsfirst(),
            Nonprofit.name.asc(),
        )
        .all()
    )
