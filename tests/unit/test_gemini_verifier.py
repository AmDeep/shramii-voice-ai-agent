"""Offline checks for the live verifier's strictly bounded lexical equivalence."""
from app.ui.verify_gemini import _mismatched_fields

EXPECTED = {
    "appliance_problem": "refrigerator not cooling",
    "address_landmark": "near Durgapur Market",
    "preferred_time": "tomorrow 10:00",
    "lang": "hi",
}


def test_equivalent_surface_variants_only():
    observed = {
        "appliance_problem": "Fridge is not cooling",
        "address_landmark": "Near Durgapur Market.",
        "preferred_time": "Tomorrow morning at 10 AM",
        "lang": "hi",
    }
    assert _mismatched_fields(observed, EXPECTED) == []


def test_wrong_content_remains_a_mismatch():
    wrong = {
        "appliance_problem": "refrigerator cooling",
        "address_landmark": "opposite Durgapur Market",
        "preferred_time": "tomorrow 10:30",
        "lang": "en",
    }
    assert _mismatched_fields(wrong, EXPECTED) == sorted(EXPECTED)


def test_missing_relation_day_or_ambiguous_time_is_not_accepted():
    for field, value in [
        ("address_landmark", "Durgapur Market"),
        ("address_landmark", "near Asansol Market"),
        ("preferred_time", "10:00"),
        ("preferred_time", "tomorrow evening 10:00"),
        ("preferred_time", "tomorrow 10"),
        ("appliance_problem", "washing machine not cooling"),
    ]:
        assert _mismatched_fields({**EXPECTED, field: value}, EXPECTED) == [field]
    assert _mismatched_fields({k: v for k, v in EXPECTED.items() if k != "lang"}, EXPECTED) == ["lang"]
