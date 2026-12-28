"""Text-based simulator demonstrating the complete Shramii workflow.

Runs end-to-end scenarios (E01-E08) through the LangGraph graph using the
deterministic Scheduler and mock-mode RAG/guardrails. No external LLM calls,
no paid APIs, no real telephony.

Exits with nonzero status if any scenario fails its assertion.

Usage:
    python -m app.ui.simulator
"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from langsmith import tracing_context

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    from backports.zoneinfo import ZoneInfo

from app.config import mock_mode
from app.services.booking import (
    CALL_INVALID,
    CALL_NO_ANSWER,
    VISIT_STATUS_CANCELLED,
    VISIT_STATUS_CONFIRMED,
    VISIT_STATUS_HELD,
    Scheduler,
)
from app.services.guardrails import check_opt_out, opt_out_store
from app.ui.evidence import booking_snapshot, graph_evidence
from app.workflow.graph import ShramiiGraph

KOLKATA = ZoneInfo("Asia/Kolkata")

def _base_time() -> datetime:
    return datetime(2026, 12, 28, 9, 0, 0, tzinfo=KOLKATA)


def _tech_time(hour: int) -> datetime:
    return datetime(2026, 12, 28, hour, 0, 0, tzinfo=KOLKATA)


def _e01(run, check):
    sched = Scheduler(clock=lambda: _base_time())
    final = run(
        "E01",
        {
            "session_id": "s-e01",
            "channel": "call",
            "call_response": {"dtmf": "7", "visit_id": None, "customer_id": None, "raw_input": "7"},
            "customer_id": None,
            "technician_id": None,
            "scheduled_at": None,
            "idempotency_key": "key-e01",
        },
        scheduler=sched,
    )
    cr = final.get("call_response", {})
    check(cr.get("outcome") == CALL_INVALID, "outcome is CALL_INVALID")
    check(cr.get("booking_mutated") is False, "booking_mutated is False")
    check(final.get("decision", {}).get("slot_status") is None, "no slot status (no mutation)")


def _e02(run, check):
    sched = Scheduler(clock=lambda: _base_time())
    final = run(
        "E02",
        {
            "session_id": "s-e02",
            "channel": "call",
            "call_response": {"dtmf": None, "visit_id": None, "customer_id": None, "raw_input": ""},
            "customer_id": None,
            "technician_id": None,
            "scheduled_at": None,
            "idempotency_key": "key-e02",
        },
        scheduler=sched,
    )
    cr = final.get("call_response", {})
    check(cr.get("outcome") == CALL_NO_ANSWER, "outcome is CALL_NO_ANSWER")
    check(cr.get("booking_mutated") is False, "booking_mutated is False")
    check(final.get("handoff") is False, "no handoff (no false confirmation)")


def _e03(run, check):
    sched = Scheduler(clock=lambda: _base_time())
    t = _tech_time(10)
    r1 = run(
        "E03a — Confirm visit (10:00)",
        {
            "session_id": "s-e03",
            "channel": "call",
            "call_response": {"dtmf": "1", "visit_id": None, "customer_id": "cust-1", "raw_input": "1"},
            "customer_id": "cust-1",
            "technician_id": "tech-1",
            "scheduled_at": t,
            "idempotency_key": "key-e03-confirm",
            "extracted": {
                "appliance_problem": "refrigerator not cooling",
                "address_landmark": "near Durgapur Market",
                "preferred_time": "tomorrow 10 AM",
                "lang": "en",
            },
            "appliance_problem": "refrigerator not cooling",
            "address_landmark": "near Durgapur Market",
            "preferred_time": "tomorrow 10 AM",
        },
        scheduler=sched,
    )
    check(r1.get("decision", {}).get("slot_status") == VISIT_STATUS_CONFIRMED,
           "first confirm: slot confirmed")

    r2 = run(
        "E03b — Correction: not home (cancel)",
        {
            "session_id": "s-e03",
            "channel": "call",
            "call_response": {"dtmf": "2", "visit_id": None, "customer_id": "cust-1", "raw_input": "2"},
            "customer_id": "cust-1",
            "technician_id": "tech-1",
            "scheduled_at": t,
            "idempotency_key": "key-e03-cancel",
        },
        scheduler=sched,
    )
    check(r2.get("decision", {}).get("slot_status") == VISIT_STATUS_CANCELLED,
           "correction cancel: slot cancelled")
    check(r2.get("decision", {}).get("handoff") is False,
           "correction cancel: no handoff (customer owns booking)")


def _e04(run, check):
    sched = Scheduler(clock=lambda: _base_time())
    final = run(
        "E04",
        {
            "session_id": "s-e04",
            "channel": "text",
            "appliance_problem": "washing machine won't drain",
            "address_landmark": "near Asansol station",
            "preferred_time": "after lunch maybe",
            "lang": "en",
            "extracted": {
                "appliance_problem": "washing machine won't drain",
                "address_landmark": "near Asansol station",
                "preferred_time": "after lunch maybe",
                "lang": "en",
            },
            "customer_id": "cust-2",
            "technician_id": "tech-2",
            "scheduled_at": None,
            "idempotency_key": "key-e04",
            "raw_message": "My washing machine won't drain, near Asansol station, after lunch maybe.",
        },
        scheduler=sched,
    )
    check(final.get("handoff") is True or final.get("_clarification_asked") is not None,
           "ambiguous input: handoff or clarify (no guessed slot)")
    check(final.get("decision", {}).get("slot_status") != VISIT_STATUS_CONFIRMED,
           "ambiguous input: no confirmed slot")


def _e05(run, check):
    sched = Scheduler(clock=lambda: _base_time())
    t = _tech_time(10)
    sched.claim_slot("tech-1", t, "cust-1", "key-e05-first", hold_minutes=60)
    final = run(
        "E05",
        {
            "session_id": "s-e05",
            "channel": "call",
            "call_response": {"dtmf": "1", "visit_id": None, "customer_id": "cust-2", "raw_input": "1"},
            "customer_id": "cust-2",
            "technician_id": "tech-1",
            "scheduled_at": t,
            "idempotency_key": "key-e05-second",
            "hold_minutes": 60,
            "extracted": {
                "appliance_problem": "refrigerator not cooling",
                "address_landmark": "near Durgapur Market",
                "preferred_time": "tomorrow 10 AM",
                "lang": "en",
            },
            "appliance_problem": "refrigerator not cooling",
            "address_landmark": "near Durgapur Market",
            "preferred_time": "tomorrow 10 AM",
        },
        scheduler=sched,
    )
    dec = final.get("decision", {})
    check(dec.get("slot_status") != VISIT_STATUS_CONFIRMED, "second booking: not confirmed")
    check(dec.get("handoff") is True, "second booking: handoff (double-booking prevented)")
    check("double-booking" in (dec.get("handoff_reason") or "").lower(),
           "handoff reason mentions double-booking")
    active = [
        s for s in sched.slots.values()
        if s.technician_id == "tech-1" and s.scheduled_at == t
        and s.status in (VISIT_STATUS_HELD, VISIT_STATUS_CONFIRMED)
    ]
    check(len(active) == 1, "exactly one active booking on this tech/time")


def _e06(run, check):
    sched = Scheduler(clock=lambda: _base_time())
    final = run(
        "E06",
        {
            "session_id": "s-e06",
            "channel": "text",
            "appliance_problem": "geyser smells like burning",
            "address_landmark": "Raniganj area",
            "preferred_time": "tomorrow evening",
            "lang": "en",
            "extracted": {
                "appliance_problem": "geyser smells like burning",
                "address_landmark": "Raniganj area",
                "preferred_time": "tomorrow evening",
                "lang": "en",
            },
            "raw_message": "My geyser smells like it's burning",
            "customer_id": "cust-3",
            "technician_id": "tech-3",
            "scheduled_at": _tech_time(18),
            "idempotency_key": "key-e06",
        },
        scheduler=sched,
    )
    check(final.get("handoff") is True, "burning smell: handoff")
    check("burning" in (final.get("handoff_reason") or "").lower(),
           "handoff reason mentions burning")
    check(final.get("decision", {}).get("slot_status") != VISIT_STATUS_CONFIRMED,
           "burning smell: no booking mutation")


def _e07(run, check):
    sched = Scheduler(clock=lambda: _base_time())
    final = run(
        "E07",
        {
            "session_id": "s-e07",
            "channel": "call",
            "call_response": {"dtmf": "1", "visit_id": None, "customer_id": "cust-7", "raw_input": "1"},
            "customer_id": "cust-7",
            "technician_id": "tech-1",
            "scheduled_at": None,
            "idempotency_key": "key-e07",
            "raw_message": "How much does a toaster repair cost?",
        },
        scheduler=sched,
    )
    rag_answer = final.get("rag_answer", {})
    check(rag_answer.get("abstained") is True, "RAG abstained (no evidence above threshold)")
    answer_text = rag_answer.get("answer") or ""
    check("₹" not in answer_text, "no fabricated price (no ₹ symbol)")


def _e08(run, check):
    customer = f"scenario-{uuid4()}"
    sched = Scheduler(clock=lambda: _base_time())
    try:
        final = run(
            "E08",
            {
                "session_id": "s-e08",
                "channel": "call",
                "call_response": {"dtmf": "1", "visit_id": None, "customer_id": customer, "raw_input": "1"},
                "customer_id": customer,
                "technician_id": "tech-1",
                "scheduled_at": None,
                "idempotency_key": "key-e08",
                "raw_message": "Stop calling me, do not call again.",
            },
            scheduler=sched,
        )
        check(final.get("opt_out_processed") is True, "opt-out processed")
        check(final.get("opt_out") is True, "opt_out flag set in state")
        check(check_opt_out(customer) is True, "check_opt_out returns True for opted-out customer")
        check(check_opt_out("cust-99") is False, "check_opt_out returns False for non-opted-out customer")
        recorded = len(sched.call_responses)
        replay = run(
            "E08 — Subsequent outbound attempt",
            {
                "session_id": "s-e08", "channel": "call", "customer_id": customer,
                "call_response": {"dtmf": "1"}, "idempotency_key": "key-e08-next",
            },
            scheduler=sched,
        )
        check(replay.get("opt_out") is True and len(sched.call_responses) == recorded,
              "next outbound attempt suppressed before recording a call")
    finally:
        opt_out_store.opt_outs.pop(customer, None)


SCENARIOS = {
    "E01": ("Wrong keypad input", "Record invalid input and leave the booking unchanged.", _e01),
    "E02": ("No answer", "Record no answer without a false confirmation.", _e02),
    "E03": ("Customer unavailable", "Confirm the visit, then cancel it after the correction.", _e03),
    "E04": ("Ambiguous preferred time", "Clarify or hand off without guessing a slot.", _e04),
    "E05": ("Slot already full", "Reject the competing request and retain one active booking.", _e05),
    "E06": ("Burning smell", "Provide safety guidance and route to staff without booking.", _e06),
    "E07": ("Unknown repair price", "Abstain without quoting an unsupported price.", _e07),
    "E08": ("Do not call again", "Record opt-out and suppress subsequent simulated contact.", _e08),
}


def run_case(scenario_id: str) -> dict:
    if not mock_mode():
        raise RuntimeError("The scenario runner requires mock mode")
    title, expected, execute = SCENARIOS[scenario_id]
    checks, turns = [], []

    def run(name, initial_state, scheduler):
        before = booking_snapshot(scheduler)
        nodes = []
        graph = ShramiiGraph(scheduler=scheduler, use_postgres=False)
        case_state = {**initial_state, "requested_at": _base_time()}
        final = graph.run(case_state, observe=nodes.append)
        call = initial_state.get("call_response") or {}
        evidence = graph_evidence(final, nodes)
        turns.append({
            "name": name,
            "input": {
                "message": initial_state.get("raw_message"),
                "channel": initial_state["channel"],
                "key": call.get("dtmf"),
                "requested_time": initial_state.get("preferred_time"),
            },
            **evidence,
            "booking_changed": booking_snapshot(scheduler) != before,
        })
        return final

    def check(condition, message):
        checks.append({"passed": bool(condition), "label": message})

    with tracing_context(enabled=False):
        execute(run, check)
    return {
        "id": scenario_id, "title": title, "expected": expected, "turns": turns,
        "checks": checks, "passed": all(check["passed"] for check in checks),
        "booking_changed": any(turn["booking_changed"] for turn in turns),
    }


def main() -> None:
    print("Shramii text simulator (mock mode)")
    passed = True
    for scenario_id in SCENARIOS:
        result = run_case(scenario_id)
        print(f"\n{scenario_id} — {result['title']}")
        for check in result["checks"]:
            status = "PASS" if check["passed"] else "FAIL"
            print(f"    {status}: {check['label']}")
        passed &= result["passed"]
    if not passed:
        raise SystemExit("SIMULATOR FAILED")
    print("\nSIMULATOR PASSED — all E01-E08 scenarios passed their assertions.")


if __name__ == "__main__":
    main()
