"""Calling Agent node — simulated outbound call with DTMF handling.

Handles DTMF 1=confirm, 2=cancel, 3=reschedule. Invalid keys and no-answer
outcomes are persisted without any booking mutation (E01, E02).

Model output is never consulted here — DTMF input is deterministic.
"""

from __future__ import annotations

from typing import Any, Optional

from app.services.booking import (
    CALL_CANCELLED,
    CALL_CONFIRMED,
    CALL_INVALID,
    CALL_NO_ANSWER,
    CALL_RESCHEDULE,
    Scheduler,
    record_call_response_module as record_call_response,
)
from app.schemas.responses import CallResponseOut
from app.workflow.state import GraphState


# DTMF key -> outcome mapping (deterministic, no LLM involved)
_DTMF_OUTCOMES = {
    "1": CALL_CONFIRMED,
    "2": CALL_CANCELLED,
    "3": CALL_RESCHEDULE,
}


def calling_agent(state: GraphState, scheduler: Scheduler) -> GraphState:
    """Process a simulated call DTMF input and record the outcome.

    Reads state['call_response'] for dtmf/visit_id/customer_id/session_id.
    Writes state['call_response'] with the recorded outcome.
    Never mutates bookings on invalid/no_answer outcomes.
    """
    session_id = state.get("session_id", "")
    call_response = state.get("call_response", {}) or {}

    dtmf: Optional[str] = call_response.get("dtmf")
    visit_id = call_response.get("visit_id")
    customer_id = call_response.get("customer_id")
    raw_input = call_response.get("raw_input")

    # No DTMF input at all = no answer (E02)
    if dtmf is None or dtmf == "":
        outcome = CALL_NO_ANSWER
        booking_mutated = False
        reason = "no answer — no booking mutation"
    else:
        outcome = _DTMF_OUTCOMES.get(dtmf, CALL_INVALID)
        if outcome == CALL_INVALID:
            booking_mutated = False
            reason = f"invalid DTMF key '{dtmf}' — no booking mutation (E01)"
        else:
            # Calling Agent records the outcome only; actual booking mutation
            # happens in Scheduling Agent. booking_mutated stays False here.
            booking_mutated = False
            reason = f"DTMF key '{dtmf}' -> outcome={outcome} (mutation deferred to scheduling agent)"

    # Persist via the deterministic scheduler (no LLM, no direct SQL)
    response = record_call_response(
        scheduler,
        visit_id=visit_id,
        dtmf=dtmf,
        outcome=outcome,
        raw_input=raw_input,
    )

    # Update state — call_response is the authoritative record
    state["call_response"] = {
        "response_id": response.response_id,
        "visit_id": response.visit_id,
        "dtmf": response.dtmf,
        "outcome": response.outcome,
        "raw_input": response.raw_input,
        "recorded_at": response.recorded_at.isoformat() if response.recorded_at else None,
        "booking_mutated": booking_mutated,
        "reason": reason,
    }
    # Preserve channel if already set (e.g. "text"); don't overwrite with "call"
    if state.get("channel") != "text":
        state["channel"] = "call"
    state["turn"] = state.get("turn", 0) + 1

    return state


def route_on_call_outcome(state: GraphState) -> str:
    """Conditional edge: route based on call outcome.

    Returns the next node name or a terminal route.
    """
    call_response = state.get("call_response", {}) or {}
    outcome = call_response.get("outcome")

    if outcome == CALL_INVALID:
        return "terminal_invalid"  # E01 — persist, no mutation, end
    if outcome == CALL_NO_ANSWER:
        return "terminal_no_answer"  # E02 — persist, no false confirmation, end
    if outcome == CALL_CONFIRMED:
        return "information_agent"  # follow-up extraction needed
    if outcome == CALL_CANCELLED:
        return "scheduling_agent"  # cancel + evaluate waitlist
    if outcome == CALL_RESCHEDULE:
        return "information_agent"  # new preferred time needed

    # Unknown outcome -> safe terminal
    return "terminal_unknown"


__all__ = ["calling_agent", "route_on_call_outcome"]
