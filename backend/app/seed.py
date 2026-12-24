"""Seed synthetic non-profits. Run from backend/: python -m app.seed

The stored data is the stale profile. The scenario notes describe what a
verification call should find later. New facts are NOT stored here.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete

from app.core.database import SessionLocal
from app.models import Call, Nonprofit, VerificationQueue, VerificationResult

NOW = datetime.now(timezone.utc)

SEED_NONPROFITS = [
    {
        "scenario": "E: verified 15 days ago; information is relatively recent.",
        "days_ago": 15,
        "name": "Green Valley Animal Rescue",
        "contact_name": "Tom Becker",
        "phone": "+1-555-0105",
        "location": "54 Green Valley Road, Chatham, IL 62629",
        "operational_status": True,
        "needs": [
            {"type": "pet food", "description": "Dry dog and cat food", "urgency": "medium"},
            {"type": "volunteers", "description": "Weekend dog walkers", "urgency": "low"},
        ],
        "storage_capacity": "600 sq ft kennel storage",
        "receiving_hours": "Tue-Sat, 10:00-17:00",
    },
    {
        "scenario": "A: verified 150 days ago; everything is still accurate.",
        "days_ago": 150,
        "name": "Riverside Community Food Bank",
        "contact_name": "Maria Delgado",
        "phone": "+1-555-0101",
        "location": "418 River Road, Springfield, IL 62704",
        "operational_status": True,
        "needs": [
            {"type": "food", "description": "Canned vegetables, rice, and pasta", "urgency": "high"},
            {"type": "volunteers", "description": "Two drivers for weekly pickup routes", "urgency": "medium"},
        ],
        "storage_capacity": "1,200 sq ft dry storage; two commercial refrigerators",
        "receiving_hours": "Mon-Fri, 9:00-16:00",
    },
    {
        "scenario": "B: verified 180 days ago; has moved to a new location.",
        "days_ago": 180,
        "name": "Northside Family Shelter",
        "contact_name": "James Okafor",
        "phone": "+1-555-0102",
        "location": "77 North Avenue, Springfield, IL 62702",
        "operational_status": True,
        "needs": [
            {"type": "shelter supplies", "description": "Blankets, pillows, and twin bed sheets", "urgency": "high"},
            {"type": "funding", "description": "Rent assistance for six families", "urgency": "medium"},
        ],
        "storage_capacity": "400 sq ft basement storage",
        "receiving_hours": "Daily, 8:00-20:00",
    },
    {
        "scenario": "C: verified 70 days ago; its needs have completely changed.",
        "days_ago": 70,
        "name": "Bright Futures Learning Center",
        "contact_name": "Aisha Rahman",
        "phone": "+1-555-0103",
        "location": "1200 Maple Street, Springfield, IL 62703",
        "operational_status": True,
        "needs": [
            {"type": "school supplies", "description": "Notebooks, pencils, and backpacks", "urgency": "medium"},
            {"type": "volunteers", "description": "After-school math tutors", "urgency": "high"},
        ],
        "storage_capacity": "Two classroom supply closets",
        "receiving_hours": "Mon-Thu, 14:00-18:00",
    },
    {
        "scenario": "D: verified 200 days ago; no longer operational.",
        "days_ago": 200,
        "name": "Lakeside Senior Support Network",
        "contact_name": "Eleanor Brooks",
        "phone": "+1-555-0104",
        "location": "230 Lakeview Drive, Springfield, IL 62707",
        "operational_status": True,
        "needs": [
            {"type": "transportation", "description": "Rides to medical appointments", "urgency": "high"},
            {"type": "food", "description": "Low-sodium meal boxes", "urgency": "medium"},
        ],
        "storage_capacity": "Small pantry, 150 sq ft",
        "receiving_hours": "Mon-Fri, 10:00-15:00",
    },
    {
        "scenario": "F: verified 30 days ago; information is relatively recent.",
        "days_ago": 30,
        "name": "Harbor Light Community Kitchen",
        "contact_name": "Priya Nair",
        "phone": "+1-555-0106",
        "location": "310 Harbor Street, Springfield, IL 62701",
        "operational_status": True,
        "needs": [
            {"type": "food", "description": "Fresh produce and proteins", "urgency": "high"},
            {"type": "volunteers", "description": "Six lunch service volunteers per day", "urgency": "high"},
        ],
        "storage_capacity": "Walk-in cooler and 800 sq ft dry storage",
        "receiving_hours": "Mon-Fri, 7:00-13:00",
    },
    {
        "scenario": "G: verified 20 days ago; the contact person has changed.",
        "days_ago": 20,
        "name": "Westfield Housing Coalition",
        "contact_name": "Robert Chen",
        "phone": "+1-555-0107",
        "location": "905 Westfield Plaza, Springfield, IL 62704",
        "operational_status": True,
        "needs": [
            {"type": "housing supplies", "description": "Move-in kits: bedding, cookware, cleaning sets", "urgency": "medium"},
            {"type": "funding", "description": "Security deposit fund", "urgency": "high"},
        ],
        "storage_capacity": "One garage unit, 300 sq ft",
        "receiving_hours": "Mon-Fri, 9:00-17:00",
    },
    {
        "scenario": "H: verified 160 days ago; receiving hours have changed.",
        "days_ago": 160,
        "name": "Sunrise Youth Mentorship",
        "contact_name": "Denise Carter",
        "phone": "+1-555-0108",
        "location": "640 Sunrise Boulevard, Springfield, IL 62711",
        "operational_status": True,
        "needs": [
            {"type": "technology", "description": "Refurbished laptops for students", "urgency": "high"},
            {"type": "volunteers", "description": "Career mentors for teens", "urgency": "medium"},
        ],
        "storage_capacity": "Locked equipment cabinet",
        "receiving_hours": "Mon-Thu, 10:00-18:00",
    },
]


def seed() -> None:
    with SessionLocal() as db:
        # There is no real data yet in Phase 1, so a clean reset is safe.
        db.execute(delete(VerificationResult))
        db.execute(delete(Call))
        db.execute(delete(VerificationQueue))
        db.execute(delete(Nonprofit))

        for item in SEED_NONPROFITS:
            fields = {k: v for k, v in item.items() if k not in ("scenario", "days_ago")}
            db.add(
                Nonprofit(
                    **fields,
                    last_verified_at=NOW - timedelta(days=item["days_ago"]),
                    last_attempted_at=None,
                )
            )
        db.commit()

    print(f"Seeded {len(SEED_NONPROFITS)} non-profits.")
    for item in SEED_NONPROFITS:
        print(f"  - {item['name']} (verified {item['days_ago']} days ago) | {item['scenario']}")


if __name__ == "__main__":
    seed()
