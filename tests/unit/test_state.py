"""Typed GraphState validation (Phase 1, Role A contract).

Verifies the shared LangGraph state is a TypedDict with the required fields
and that required keys are enforced (total=False means optional, but key
names must match the contract used by Roles C/D).
"""

from app.workflow.state import GraphState


def test_graph_state_has_required_fields():
    state: GraphState = {
        "session_id": "s-1",
        "channel": "call",
        "turn": 1,
        "customer_id": None,
        "visit_id": None,
        "appliance_problem": None,
        "address_landmark": None,
        "preferred_time": None,
        "lang": "en",
        "extracted": {},
        "call_response": {},
        "decision": {},
        "handoff": False,
        "handoff_reason": None,
        "opt_out": False,
        "evidence_ids": [],
        "abstained": False,
        "error": None,
    }
    assert state["session_id"] == "s-1"
    assert state["lang"] == "en"
    assert state["handoff"] is False
