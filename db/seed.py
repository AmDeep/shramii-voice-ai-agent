"""Synthetic fixture seeder for the Shramii assignment.

Reproducible: running twice yields the same dataset (idempotent seed).
All data is synthetic — Paschim Bardhaman mock locations only.
No real addresses, phone numbers, or customer data.

Counts asserted by tests:
- 4 locations, 3 technicians, 10 booked visits for tomorrow, 4 waitlist customers
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - Python < 3.9 fallback
    from backports.zoneinfo import ZoneInfo

KOLKATA = ZoneInfo("Asia/Kolkata")


# --- synthetic fixture data ----------------------------------------------

LOCATIONS: List[Dict] = [
    {"name": "Durgapur", "area": "Paschim Bardhaman"},
    {"name": "Asansol", "area": "Paschim Bardhaman"},
    {"name": "Raniganj", "area": "Paschim Bardhaman"},
    {"name": "Andal", "area": "Paschim Bardhaman"},
]

SKILLS: List[Dict] = [
    {"name": "refrigerator"},
    {"name": "washing_machine"},
    {"name": "geyser"},
]

TECHNICIANS: List[Dict] = [
    {"name": "Technician A", "location": "Durgapur", "skills": ["refrigerator", "geyser"]},
    {"name": "Technician B", "location": "Asansol", "skills": ["washing_machine"]},
    {"name": "Technician C", "location": "Raniganj", "skills": ["refrigerator", "washing_machine", "geyser"]},
]

# 10 booked visits for tomorrow (Asia/Kolkata)
VISITS: List[Dict] = [
    {"customer": "Customer 1", "technician": "Technician A", "hour": 9,  "status": "confirmed"},
    {"customer": "Customer 2", "technician": "Technician B", "hour": 10, "status": "confirmed"},
    {"customer": "Customer 3", "technician": "Technician C", "hour": 11, "status": "confirmed"},
    {"customer": "Customer 4", "technician": "Technician A", "hour": 12, "status": "confirmed"},
    {"customer": "Customer 5", "technician": "Technician B", "hour": 14, "status": "confirmed"},
    {"customer": "Customer 6", "technician": "Technician C", "hour": 15, "status": "confirmed"},
    {"customer": "Customer 7", "technician": "Technician A", "hour": 16, "status": "confirmed"},
    {"customer": "Customer 8", "technician": "Technician B", "hour": 17, "status": "confirmed"},
    {"customer": "Customer 9", "technician": "Technician C", "hour": 18, "status": "confirmed"},
    {"customer": "Customer 10","technician": "Technician A", "hour": 19, "status": "confirmed"},
]

# 4 waiting-list customers
WAITLIST: List[Dict] = [
    {"customer": "Waitlist 1", "location": "Durgapur", "skill": "refrigerator", "eligible": True},
    {"customer": "Waitlist 2", "location": "Asansol",  "skill": "washing_machine", "eligible": True},
    {"customer": "Waitlist 3", "location": "Raniganj", "skill": "geyser", "eligible": True},
    {"customer": "Waitlist 4", "location": "Andal",    "skill": "refrigerator", "eligible": False},
]


def tomorrow_at(hour: int) -> datetime:
    """Return tomorrow at the given hour in Asia/Kolkata."""
    now = datetime.now(KOLKATA)
    tomorrow = (now + timedelta(days=1)).replace(hour=hour, minute=0, second=0, microsecond=0)
    return tomorrow


def build_fixture_records() -> Dict[str, List[Dict]]:
    """Build the complete synthetic fixture dataset (pure data, no DB connection)."""
    records: Dict[str, List[Dict]] = {
        "locations": [],
        "skills": [],
        "technicians": [],
        "technician_skills": [],
        "customers": [],
        "visits": [],
        "call_responses": [],
        "waitlist": [],
    }

    # Locations
    for loc in LOCATIONS:
        records["locations"].append(loc)

    # Skills
    for skill in SKILLS:
        records["skills"].append(skill)

    # Technicians + technician_skills
    skill_index = {s["name"]: i + 1 for i, s in enumerate(SKILLS)}
    location_index = {l["name"]: i + 1 for i, l in enumerate(LOCATIONS)}
    for i, tech in enumerate(TECHNICIANS):
        records["technicians"].append({
            "id": i + 1,
            "name": tech["name"],
            "location_id": location_index[tech["location"]],
        })
        for skill_name in tech["skills"]:
            records["technician_skills"].append({
                "technician_id": i + 1,
                "skill_id": skill_index[skill_name],
            })

    # Customers (10 visit customers + 4 waitlist customers)
    all_customers = [v["customer"] for v in VISITS] + [w["customer"] for w in WAITLIST]
    for i, name in enumerate(all_customers):
        records["customers"].append({
            "id": i + 1,
            "name": name,
            "phone_syn": f"+91-9XXXX-{1000 + i:04d}",   # synthetic
            "address_landmark": f"Near {LOCATIONS[i % len(LOCATIONS)]['name']} Market",  # synthetic
            "opt_out": False,
        })

    # Visits for tomorrow
    tech_index = {t["name"]: i + 1 for i, t in enumerate(TECHNICIANS)}
    for i, visit in enumerate(VISITS):
        records["visits"].append({
            "id": i + 1,
            "customer_id": i + 1,
            "technician_id": tech_index[visit["technician"]],
            "scheduled_at": tomorrow_at(visit["hour"]),
            "status": visit["status"],
            "hold_expires_at": None,
            "idempotency_key": f"seed-visit-{i + 1}",
            "reason": "seeded fixture",
        })

    # Waitlist
    for i, wl in enumerate(WAITLIST):
        records["waitlist"].append({
            "id": i + 1,
            "customer_id": len(VISITS) + i + 1,
            "location_id": location_index[wl["location"]],
            "skill_id": skill_index[wl["skill"]],
            "eligible": wl["eligible"],
        })

    return records


# Expected counts (tests assert these exact numbers)
EXPECTED_COUNTS = {
    "locations": 4,
    "technicians": 3,
    "visits": 10,
    "waitlist": 4,
    "skills": 3,
}
