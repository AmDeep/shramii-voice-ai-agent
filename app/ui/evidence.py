"""Public projections of synthetic graph and scheduler state."""

from app.services.booking import Scheduler


def booking_snapshot(scheduler: Scheduler) -> dict:
    return {
        key: (slot.slot_id, slot.status, slot.customer_id)
        for key, slot in scheduler.slots.items()
    }


def graph_evidence(state: dict, activity: list[str]) -> dict:
    call = state.get("call_response") or {}
    decision = state.get("decision") or {}
    extraction = state.get("extracted") or {}
    rag = state.get("rag_answer") or {}
    return {
        "activity": activity,
        "call_outcome": call.get("outcome"),
        "extracted": {
            key: extraction[key]
            for key in ("appliance_problem", "address_landmark", "preferred_time", "lang")
            if extraction.get(key) is not None
        },
        "booking_status": decision.get("slot_status"),
        "decision_reason": decision.get("reason"),
        "handoff": bool(state.get("handoff")),
        "handoff_reason": state.get("handoff_reason"),
        "opt_out": bool(state.get("opt_out")),
        "clarification": state.get("_clarification_asked"),
        "answer": rag.get("answer"),
        "abstained": bool(rag.get("abstained")),
        "evidence_ids": rag.get("evidence_ids") or [],
    }
