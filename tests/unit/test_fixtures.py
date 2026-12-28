"""Fixture validity tests — synthetic dataset counts (Phase 1 exit criteria).

Asserts the exact synthetic dataset: 4 locations, 3 technicians, 10 visits,
4 waitlist customers, 3 skills. Idempotent seed: build_fixture_records()
called twice yields identical data.
"""

import json
import os
from datetime import datetime, timedelta

from app.schemas.extraction import Extraction
from db.seed import EXPECTED_COUNTS, KOLKATA, build_fixture_records


def test_fixture_counts_match_expected():
    records = build_fixture_records()
    for key, expected in EXPECTED_COUNTS.items():
        actual = len(records[key])
        assert actual == expected, f"{key}: expected {expected}, got {actual}"


def test_visits_all_for_tomorrow():
    records = build_fixture_records()
    tomorrow = datetime.now(KOLKATA).date() + timedelta(days=1)
    for visit in records["visits"]:
        assert visit["status"] == "confirmed"
        assert visit["scheduled_at"].date() == tomorrow
        assert visit["idempotency_key"] is not None


def test_seed_idempotent():
    first = build_fixture_records()
    second = build_fixture_records()
    assert first == second


def test_waitlist_has_eligible_and_ineligible():
    records = build_fixture_records()
    eligible = [w for w in records["waitlist"] if w["eligible"]]
    ineligible = [w for w in records["waitlist"] if not w["eligible"]]
    assert len(eligible) == 3
    assert len(ineligible) == 1


def test_bilingual_examples_match_extraction_schema():
    """Every training/bilingual.jsonl example validates against the Extraction schema;
    exactly 5 English and 5 Hindi examples; human-labelled, not model-generated."""
    path = os.path.join(os.path.dirname(__file__), "..", "..", "training", "bilingual.jsonl")
    langs = {"en": 0, "hi": 0}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            example = json.loads(line)
            assert set(example.keys()) == {"id", "lang", "input", "extraction"}, example
            assert example["lang"] in ("en", "hi")
            langs[example["lang"]] += 1
            ext = example["extraction"]
            Extraction(
                appliance_problem=ext["appliance_problem"],
                address_landmark=ext["address_landmark"],
                preferred_time=ext["preferred_time"],
                lang=ext["lang"],
            )
    assert langs == {"en": 5, "hi": 5}, langs


def test_ac_examples_are_deliberate_unsupported_cases():
    """ex-9/ex-10 extract 'AC leaking water' but no technician has AC skill
    (seed.py skills: refrigerator, washing_machine, geyser only).
    These are deliberate unsupported-appliance cases: extraction validates
    but scheduling cannot match a technician → safe handoff, no booking mutation."""
    from db.seed import build_fixture_records

    records = build_fixture_records()
    all_tech_skills = set()
    for ts in records["technician_skills"]:
        # skill_id maps to skills list index
        skill_name = records["skills"][ts["skill_id"] - 1]["name"]
        all_tech_skills.add(skill_name)

    path = os.path.join(os.path.dirname(__file__), "..", "..", "training", "bilingual.jsonl")
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            example = json.loads(line)
            if example["id"] in ("ex-9", "ex-10"):
                assert "ac" in example["extraction"]["appliance_problem"].lower(), example
                assert "ac" not in all_tech_skills, (
                    "AC should not be a technician skill; ex-9/ex-10 are unsupported cases"
                )
