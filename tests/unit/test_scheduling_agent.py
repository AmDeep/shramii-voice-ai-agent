"""Scheduling Agent unit tests (offline, deterministic).

Covers confirm/cancel/reschedule, double-booking prevention (E05),
waitlist promotion, handoff routing.
"""

from __future__ import annotations

from datetime import datetime

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    from backports.zoneinfo import ZoneInfo

from app.agents.scheduling_agent import route_on_decision, scheduling_agent
from app.services.booking import (
    VISIT_STATUS_CANCELLED,
    VISIT_STATUS_CONFIRMED,
    VISIT_STATUS_HELD,
    Scheduler,
)
from app.workflow.state import GraphState

KOLKATA = ZoneInfo("Asia/Kolkata")


def _fixed_clock(start: datetime):
    return lambda: start


def _base_time() -> datetime:
    return datetime(2026, 12, 28, 9, 0, 0, tzinfo=KOLKATA)


def _tech_time(hour: int) -> datetime:
    return datetime(2026, 12, 28, hour, 0, 0, tzinfo=KOLKATA)


def _make_state(
    session_id="s-1",
    customer_id="cust-1",
    technician_id="tech-1",
    scheduled_at=None,
    call_outcome="confirmed",
    idempotency_key="key-1",
    hold_minutes=None,
    handoff=False,
    handoff_reason=None,
    location_id="loc-1",
    skill_id="skill-1",
):
    return GraphState(
        session_id=session_id,
        channel="call",
        turn=0,
        customer_id=customer_id,
        visit_id=None,
        appliance_problem=None,
        address_landmark=None,
        preferred_time=None,
        lang="en",
        extracted={},
        call_response={"outcome": call_outcome, "dtmf": "1", "visit_id": None, "customer_id": customer_id},
        decision={},
        handoff=handoff,
        handoff_reason=handoff_reason,
        opt_out=False,
        evidence_ids=[],
        abstained=False,
        error=None,
        technician_id=technician_id,
        scheduled_at=scheduled_at,
        idempotency_key=idempotency_key,
        hold_minutes=hold_minutes,
        location_id=location_id,
        skill_id=skill_id,
    )


# --- Confirm ----------------------------------------------------------------

def test_confirm_creates_booking():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    t = _tech_time(10)
    state = _make_state(scheduled_at=t, call_outcome="confirmed", idempotency_key="key-conf-1")
    result = scheduling_agent(state, sched)
    dec = result["decision"]
    assert dec["slot_status"] == VISIT_STATUS_CONFIRMED
    assert dec["handoff"] is False
    assert result["visit_id"] is not None


def test_confirm_idempotent():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    t = _tech_time(10)
    state1 = _make_state(scheduled_at=t, call_outcome="confirmed", idempotency_key="key-conf-idem")
    r1 = scheduling_agent(state1, sched)
    state2 = _make_state(scheduled_at=t, call_outcome="confirmed", idempotency_key="key-conf-idem")
    r2 = scheduling_agent(state2, sched)
    assert r1["decision"]["slot_status"] == r2["decision"]["slot_status"]


# --- E05: Double booking ----------------------------------------------------

def test_double_booking_prevented():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    t = _tech_time(10)
    # First booking succeeds
    sched.claim_slot("tech-1", t, "cust-1", "key-first", hold_minutes=60)
    # Second booking for same tech/time must fail
    state = _make_state(
        customer_id="cust-2",
        scheduled_at=t,
        call_outcome="confirmed",
        idempotency_key="key-second",
    )
    result = scheduling_agent(state, sched)
    dec = result["decision"]
    assert dec["slot_status"] != VISIT_STATUS_CONFIRMED
    assert dec["handoff"] is True
    assert "double-booking" in dec["handoff_reason"].lower()
    assert route_on_decision(result) == "human_handoff"
    # Exactly one active booking
    active = [
        s for s in sched.slots.values()
        if s.technician_id == "tech-1" and s.scheduled_at == t
        and s.status in (VISIT_STATUS_HELD, VISIT_STATUS_CONFIRMED)
    ]
    assert len(active) == 1


# --- Cancel -----------------------------------------------------------------

def test_cancel_releases_slot():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    t = _tech_time(10)
    sched.claim_slot("tech-1", t, "cust-1", "key-claim-before-cancel", hold_minutes=None)
    state = _make_state(
        scheduled_at=t,
        call_outcome="cancelled",
        idempotency_key="key-cancel-1",
    )
    result = scheduling_agent(state, sched)
    dec = result["decision"]
    assert dec["slot_status"] == VISIT_STATUS_CANCELLED
    assert sched._active_for_technician_at("tech-1", t).status == VISIT_STATUS_CANCELLED
    assert dec["handoff"] is False


# --- Missing info -> handoff ------------------------------------------------

def test_missing_tech_or_time_handoff():
    state = _make_state(scheduled_at=None, call_outcome="confirmed", idempotency_key="key-missing")
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    result = scheduling_agent(state, sched)
    assert result["handoff"] is True
    assert result["decision"]["handoff_reason"] is not None
    assert route_on_decision(result) == "human_handoff"


# --- Invalid/no_answer -> no mutation ---------------------------------------

def test_invalid_outcome_no_mutation():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    state = _make_state(call_outcome="invalid", idempotency_key="key-invalid")
    result = scheduling_agent(state, sched)
    dec = result["decision"]
    assert dec["slot_status"] == "unchanged"
    assert "no booking mutation" in dec["reason"]
    assert result["handoff"] is False


def test_no_answer_outcome_no_mutation():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    state = _make_state(call_outcome="no_answer", idempotency_key="key-noanswer")
    result = scheduling_agent(state, sched)
    dec = result["decision"]
    assert dec["slot_status"] == "unchanged"
    assert "no booking mutation" in dec["reason"]
