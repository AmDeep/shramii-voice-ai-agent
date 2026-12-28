"""Calling Agent unit tests (offline, deterministic, no external APIs).

Covers E01 (invalid key), E02 (no answer), confirm/cancel/reschedule routing.
"""

from __future__ import annotations

from datetime import datetime

import pytest

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    from backports.zoneinfo import ZoneInfo

from app.agents.calling_agent import calling_agent, route_on_call_outcome
from app.services.booking import (
    CALL_CANCELLED,
    CALL_CONFIRMED,
    CALL_INVALID,
    CALL_NO_ANSWER,
    CALL_RESCHEDULE,
    Scheduler,
)
from app.workflow.state import GraphState

KOLKATA = ZoneInfo("Asia/Kolkata")


def _fixed_clock(start: datetime):
    return lambda: start


def _base_time() -> datetime:
    return datetime(2026, 12, 28, 9, 0, 0, tzinfo=KOLKATA)


def _make_state(session_id="s-1", dtmf=None, visit_id=None, customer_id=None, raw_input=None):
    return GraphState(
        session_id=session_id,
        channel="call",
        turn=0,
        customer_id=customer_id,
        visit_id=visit_id,
        appliance_problem=None,
        address_landmark=None,
        preferred_time=None,
        lang="en",
        extracted={},
        call_response={
            "dtmf": dtmf,
            "visit_id": visit_id,
            "customer_id": customer_id,
            "raw_input": raw_input,
        },
        decision={},
        handoff=False,
        handoff_reason=None,
        opt_out=False,
        evidence_ids=[],
        abstained=False,
        error=None,
    )


# --- E01: Invalid key "7" ---------------------------------------------------

def test_invalid_key_persists_no_booking_mutation():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    state = _make_state(dtmf="7", raw_input="7")
    result = calling_agent(state, sched)
    cr = result["call_response"]
    assert cr["outcome"] == CALL_INVALID
    assert cr["booking_mutated"] is False
    assert "no booking mutation" in cr["reason"]
    assert route_on_call_outcome(result) == "terminal_invalid"


def test_invalid_key_other_than_123():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    state = _make_state(dtmf="9", raw_input="9")
    result = calling_agent(state, sched)
    assert result["call_response"]["outcome"] == CALL_INVALID
    assert result["call_response"]["booking_mutated"] is False


# --- E02: No answer ---------------------------------------------------------

def test_no_answer_persists_no_false_confirmation():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    state = _make_state(dtmf=None, raw_input="")
    result = calling_agent(state, sched)
    cr = result["call_response"]
    assert cr["outcome"] == CALL_NO_ANSWER
    assert cr["booking_mutated"] is False
    assert "no answer" in cr["reason"]
    assert route_on_call_outcome(result) == "terminal_no_answer"


def test_no_answer_empty_string():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    state = _make_state(dtmf="", raw_input="")
    result = calling_agent(state, sched)
    assert result["call_response"]["outcome"] == CALL_NO_ANSWER


# --- DTMF 1/2/3 routing -----------------------------------------------------

def test_dtmf_1_confirmed_records_intent_not_mutation():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    state = _make_state(dtmf="1", customer_id="cust-1", raw_input="1")
    before_slots = dict(sched.slots)
    result = calling_agent(state, sched)
    cr = result["call_response"]
    assert cr["outcome"] == CALL_CONFIRMED
    assert cr["booking_mutated"] is False, "calling_agent records intent only; mutation deferred to scheduling_agent"
    assert cr["reason"].startswith("DTMF key '1' -> outcome=confirmed")
    # Scheduler state must be unchanged — no slot claimed/confirmed by calling_agent alone
    assert sched.slots == before_slots, "calling_agent must not mutate scheduler slots"
    assert route_on_call_outcome(result) == "information_agent"


def test_dtmf_2_cancelled_records_intent_not_mutation():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    state = _make_state(dtmf="2", customer_id="cust-1", raw_input="2")
    before_slots = dict(sched.slots)
    result = calling_agent(state, sched)
    cr = result["call_response"]
    assert cr["outcome"] == CALL_CANCELLED
    assert cr["booking_mutated"] is False, "calling_agent records intent only; mutation deferred to scheduling_agent"
    assert cr["reason"].startswith("DTMF key '2' -> outcome=cancelled")
    # Scheduler state must be unchanged — no slot cancelled by calling_agent alone
    assert sched.slots == before_slots, "calling_agent must not mutate scheduler slots"
    assert route_on_call_outcome(result) == "scheduling_agent"


def test_dtmf_3_reschedule_records_intent_not_mutation():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    state = _make_state(dtmf="3", customer_id="cust-1", raw_input="3")
    before_slots = dict(sched.slots)
    result = calling_agent(state, sched)
    cr = result["call_response"]
    assert cr["outcome"] == CALL_RESCHEDULE
    assert cr["booking_mutated"] is False, "calling_agent records intent only; mutation deferred to scheduling_agent"
    assert cr["reason"].startswith("DTMF key '3' -> outcome=reschedule")
    # Scheduler state must be unchanged — no slot rescheduled by calling_agent alone
    assert sched.slots == before_slots, "calling_agent must not mutate scheduler slots"
    assert route_on_call_outcome(result) == "information_agent"


# --- Turn counter -----------------------------------------------------------

def test_turn_incremented():
    sched = Scheduler(clock=_fixed_clock(_base_time()))
    state = _make_state(dtmf="1")
    state["turn"] = 5
    result = calling_agent(state, sched)
    assert result["turn"] == 6
