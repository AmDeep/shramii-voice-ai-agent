"""Decision / Scheduling Agent node.

Invokes the deterministic Scheduler (app.services.booking) to claim/confirm/
cancel slots, checks double-booking prevention, evaluates waitlist promotion,
and produces a Decision with a concise reason per recommendation.

LLM behavior is separated from scheduling rules — the Scheduler is pure Python
and never consults a model. Model outputs (from Information Agent) are treated
as untrusted suggestions and validated before any scheduling call.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.booking import (
    Scheduler,
)
from app.services.booking import (
    claim_slot_module as claim_slot,
)
from app.services.booking import (
    promote_waitlist_module as promote_waitlist,
)
from app.workflow.state import GraphState


def scheduling_agent(state: GraphState, scheduler: Scheduler) -> GraphState:
    """Make a scheduling decision based on validated extraction + call outcome.

    Reads: session_id, customer_id, technician_id (or resolves), scheduled_at
    (from preferred_time), idempotency_key, call_response.outcome.
    Writes: state['decision'], state['visit_id'], state['handoff'], etc.

    Never writes to PostgreSQL directly — all mutations go through Scheduler
    methods which Phase 4 will back with real DB transactions.
    """
    session_id = state.get("session_id", "")
    customer_id = state.get("customer_id")
    call_response = state.get("call_response", {}) or {}
    outcome = call_response.get("outcome")

    technician_id = state.get("technician_id")
    scheduled_at = state.get("scheduled_at")  # datetime or None
    idempotency_key = state.get("idempotency_key") or f"sched-{session_id}"
    hold_minutes = state.get("hold_minutes")

    decision: dict[str, Any] = {
        "session_id": session_id,
        "technician_id": technician_id,
        "scheduled_at": scheduled_at.isoformat() if isinstance(scheduled_at, datetime) else None,
        "customer_id": customer_id,
        "slot_status": None,
        "reason": None,
        "handoff": False,
        "handoff_reason": None,
        "alternative_offered": False,
        "waitlist_promoted": False,
    }

    # --- route by call outcome ---------------------------------------------
    if outcome == "cancelled":
        # Cancel the visit and release the slot
        if technician_id and scheduled_at:
            # Ownership validation: customer must own the booking they cancel
            existing = scheduler._active_for_technician_at(technician_id, scheduled_at)
            if existing and existing.customer_id and existing.customer_id != customer_id:
                decision["handoff"] = True
                decision["handoff_reason"] = f"cannot cancel — booking owned by another customer ({existing.customer_id})"
                decision["reason"] = "ownership mismatch"
            else:
                result = scheduler.cancel_slot(
                    technician_id=technician_id,
                    scheduled_at=scheduled_at,
                    idempotency_key=idempotency_key,
                    customer_id=customer_id,
                    visit_id=call_response.get("visit_id") or state.get("visit_id"),
                )
                decision["slot_status"] = "cancelled" if result.ok else None
                decision["reason"] = result.reason or "cancelled"
                if result.ok and result.slot:
                    decision["waitlist_promoted"] = True
                    wl = promote_waitlist(
                        scheduler,
                        location_id=state.get("location_id", ""),
                        skill_id=state.get("skill_id", ""),
                    )
                    if wl:
                        decision["alternative_offered"] = True
                        decision["reason"] += f"; waitlist offer to {wl.customer_id}"
        else:
            decision["reason"] = "cancel requested but no technician/time identified"
            decision["handoff"] = True
            decision["handoff_reason"] = "cannot cancel — missing technician/time"

    elif outcome == "confirmed":
        # Claim or confirm a slot
        if not technician_id or not scheduled_at or not customer_id:
            decision["handoff"] = True
            decision["handoff_reason"] = "cannot confirm — missing technician, time, or customer"
            decision["reason"] = "insufficient info for booking"
        else:
            result = claim_slot(
                scheduler,
                technician_id=technician_id,
                scheduled_at=scheduled_at,
                customer_id=customer_id,
                idempotency_key=idempotency_key,
                hold_minutes=hold_minutes,
                reason="customer confirmed via DTMF",
            )
            decision["slot_status"] = result.slot.status if result.slot else None
            decision["reason"] = result.reason or "no reason"
            if not result.ok:
                # Double-booking attempt -> offer alternative / handoff (E05)
                if result.slot and result.slot.is_active:
                    decision["handoff"] = True
                    decision["handoff_reason"] = "double-booking prevented — slot already active"
                    # Offer waitlist alternative
                    wl = promote_waitlist(
                        scheduler,
                        location_id=state.get("location_id", ""),
                        skill_id=state.get("skill_id", ""),
                    )
                    if wl:
                        decision["alternative_offered"] = True
                        decision["reason"] += f"; alternative waitlist customer: {wl.customer_id}"
            state["visit_id"] = result.slot.slot_id if result.slot else None

    elif outcome == "reschedule":
        target = state.get("new_scheduled_at")
        visit_id = call_response.get("visit_id") or state.get("visit_id")
        if technician_id and scheduled_at and customer_id and visit_id and target:
            result = scheduler.reschedule_slot(
                technician_id, scheduled_at, target, customer_id, visit_id, idempotency_key,
            )
            decision["reason"] = result.reason
            decision["handoff"] = not result.ok
            if result.ok:
                decision["slot_status"] = result.slot.status
                decision["scheduled_at"] = result.slot.scheduled_at.isoformat()
                state["visit_id"] = result.slot.slot_id
                state["_booking_mutated"] = not result.replayed
        else:
            decision["handoff"] = True
            decision["reason"] = "original visit and an explicit new time are required"
        if decision["handoff"]:
            decision["handoff_reason"] = decision["reason"]

    elif outcome in ("invalid", "no_answer"):
        # No booking mutation (E01, E02)
        decision["slot_status"] = "unchanged"
        decision["reason"] = f"outcome={outcome} — no booking mutation"
        decision["handoff"] = False

    else:
        decision["handoff"] = True
        decision["handoff_reason"] = f"unknown call outcome: {outcome}"
        decision["reason"] = "unsafe — cannot schedule without valid outcome"

    # --- guardrail: handoff for urgent/ambiguous ---------------------------
    if state.get("handoff") and not decision["handoff"]:
        decision["handoff"] = True
        decision["handoff_reason"] = state.get("handoff_reason", "human review required")

    state["decision"] = decision
    state["handoff"] = decision["handoff"]
    state["handoff_reason"] = decision["handoff_reason"]
    state["turn"] = state.get("turn", 0) + 1

    return state


def route_on_decision(state: GraphState) -> str:
    """Conditional edge after Scheduling Agent decision.

    Routes: confirmed/cancelled -> terminal; handoff -> human_handoff;
    alternative offered -> terminal_with_alternative.
    """
    if state.get("handoff"):
        return "human_handoff"
    decision = state.get("decision", {}) or {}
    if decision.get("alternative_offered"):
        return "terminal_alternative"
    return "terminal_success"


__all__ = ["scheduling_agent", "route_on_decision"]
