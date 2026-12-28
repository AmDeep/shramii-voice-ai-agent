"""Guardrails unit tests (offline, deterministic).

Covers safety detection (burning/gas/water leak), opt-out (E08),
opt-out suppression, no repair instructions.
"""

from __future__ import annotations

from app.services.guardrails import (
    check_opt_out,
    check_safety,
    is_opt_out,
    record_opt_out,
)


# --- Safety detection -------------------------------------------------------

def test_burning_smell_detected():
    result = check_safety("My geyser smells like it's burning")
    assert result is not None
    assert result["trigger"] == "burning_smell"
    assert result["handoff"] is True
    assert "switch off" in result["guidance"].lower()
    assert "mains" in result["guidance"].lower()
    assert "repair yourself" not in result["guidance"].lower()
    assert "open it" not in result["guidance"].lower()


def test_hindi_burning_smell_detected():
    result = check_safety("मेरा हीटर जल रहा है")
    assert result is not None
    assert result["trigger"] == "burning_smell"
    assert result["handoff"] is True


def test_gas_smell_detected():
    result = check_safety("I smell gas near the stove")
    assert result is not None
    assert result["trigger"] == "gas_smell"
    assert result["handoff"] is True
    assert "evacuate" in result["guidance"].lower()


def test_water_leak_detected():
    result = check_safety("Water leak near the washing machine electronics")
    assert result is not None
    assert result["trigger"] == "water_leak"
    assert result["handoff"] is True


def test_safe_input_no_trigger():
    result = check_safety("My refrigerator is not cooling")
    assert result is None


# --- Opt-out (E08) ----------------------------------------------------------

def test_opt_out_detected_english():
    assert is_opt_out("do not call me again") is True
    assert is_opt_out("stop calling") is True
    assert is_opt_out("no more calls") is True


def test_opt_out_detected_hindi():
    assert is_opt_out("मुझे फोन मत करना") is True
    assert is_opt_out("फोन मत करो") is True


def test_opt_out_not_detected_for_normal_text():
    assert is_opt_out("My refrigerator is not cooling") is False
    assert is_opt_out("Please confirm my appointment") is False


def test_record_and_check_opt_out():
    result = record_opt_out("cust-42", "customer requested no more calls")
    assert result.opt_out is True
    assert result.suppressed is True
    assert result.customer_id == "cust-42"
    assert result.reason == "customer requested no more calls"

    assert check_opt_out("cust-42") is True
    assert check_opt_out("cust-99") is False
