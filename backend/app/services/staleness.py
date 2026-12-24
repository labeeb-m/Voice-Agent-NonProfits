"""Find non-profits whose stored data is stale and ready to verify."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Nonprofit

# A profile is stale when it was last verified this many days ago or more.
STALE_DAYS = 90

# Do not call the same non-profit again within this many hours.
COOLDOWN_HOURS = 24


def is_cooling_down(nonprofit: Nonprofit, now: datetime | None = None) -> bool:
    """True when this non-profit was attempted within the cooldown window."""
    now = now or datetime.now(timezone.utc)
    if nonprofit.last_attempted_at is None:
        return False
    return nonprofit.last_attempted_at > now - timedelta(hours=COOLDOWN_HOURS)


def get_stale_nonprofits(db: Session, now: datetime | None = None) -> list[Nonprofit]:
    """Return stale non-profits, most stale first.

    A non-profit is stale when last_verified_at is null, or at or before the
    cutoff. Cooling-down rows stay in this list. Use is_cooling_down to see if
    a call is allowed now.

    Non-profits never verified come first, then the oldest verified ones.
    """
    now = now or datetime.now(timezone.utc)
    stale_cutoff = now - timedelta(days=STALE_DAYS)

    return (
        db.query(Nonprofit)
        .filter(
            or_(
                Nonprofit.last_verified_at.is_(None),
                Nonprofit.last_verified_at <= stale_cutoff,
            ),
        )
        .order_by(
            Nonprofit.last_verified_at.asc().nullsfirst(),
            Nonprofit.name.asc(),
        )
        .all()
    )


def get_recent_nonprofits(db: Session, now: datetime | None = None) -> list[Nonprofit]:
    """Return non-profits verified within STALE_DAYS, newest first."""
    now = now or datetime.now(timezone.utc)
    stale_cutoff = now - timedelta(days=STALE_DAYS)

    return (
        db.query(Nonprofit)
        .filter(
            Nonprofit.last_verified_at.is_not(None),
            Nonprofit.last_verified_at > stale_cutoff,
        )
        .order_by(Nonprofit.last_verified_at.desc())
        .all()
    )
