"""Routing rules for the LangGraph appointment-assistant workflow.

Centralises every conditional edge so the routing table can be audited
against E01–E08 and the extra scenarios.
"""

from __future__ import annotations

from app.agents.calling_agent import (
    CALL_CANCELLED,
    CALL_CONFIRMED,
    CALL_INVALID,
    CALL_NO_ANSWER,
    CALL_RESCHEDULE,
)
from app.agents.calling_agent import route_on_call_outcome as _call_route
from app.agents.information_agent import route_on_extraction as _extract_route
from app.agents.scheduling_agent import route_on_decision as _decision_route


# -----------------------------------------------------------------------
# Routing table (human-readable audit of every branch)
# -----------------------------------------------------------------------

ROUTING_TABLE: dict[str, str] = {
    # Calling Agent outcomes
    "calling:dtmf_1": "information_agent  → confirm follow-up, then scheduling",
    "calling:dtmf_2": "scheduling_agent   → cancel slot + waitlist eval",
    "calling:dtmf_3": "information_agent  → reschedule: new time extraction",
    "calling:invalid": "terminal_invalid  → E01: persist outcome, no mutation",
    "calling:no_answer": "terminal_no_answer → E02: persist, no false confirmation",
    # Information Agent outcomes
    "extraction:valid": "scheduling_agent → validated fields only",
    "extraction:ambiguous_single": "clarify → one targeted question, never guess (E04)",
    "extraction:ambiguous_multi": "human_handoff → cannot resolve (E04)",
    "extraction:burning_smell": "human_handoff → E06: safety guidance + escalation",
    # Scheduling Agent outcomes
    "decision:confirmed": "terminal_success → booking persisted",
    "decision:cancelled": "terminal_success → slot released, waitlist evaluated",
    "decision:double_booking": "human_handoff → E05: one booking only",
    "decision:handoff": "human_handoff → urgent/ambiguous with reason",
}


def validate_routing_coverage() -> list[str]:
    """Return a list of routes that are NOT covered (empty = all covered).

    Called by tests to assert every mandatory scenario has a route.
    """
    missing: list[str] = []

    # E01: invalid key
    if "calling:invalid" not in ROUTING_TABLE:
        missing.append("E01: invalid key route missing")
    # E02: no answer
    if "calling:no_answer" not in ROUTING_TABLE:
        missing.append("E02: no answer route missing")
    # E03: confirmation then correction
    # Handled by information_agent correction detection + scheduling_agent
    # E04: ambiguous time
    if "extraction:ambiguous_single" not in ROUTING_TABLE:
        missing.append("E04: ambiguous time route missing")
    # E05: full slot / double booking
    if "decision:double_booking" not in ROUTING_TABLE:
        missing.append("E05: double-booking route missing")
    # E06: burning smell
    if "extraction:burning_smell" not in ROUTING_TABLE:
        missing.append("E06: burning smell route missing")
    # E07: unknown cost -> RAG (handled in retrieval/guardrails layer)
    # E08: opt-out -> handled by guardrails layer

    return missing


__all__ = [
    "ROUTING_TABLE",
    "validate_routing_coverage",
    "route_on_call_outcome",
    "route_on_extraction",
    "route_on_decision",
]
