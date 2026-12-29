"""LangGraph state graph for the Shramii appointment assistant.

Nodes: calling_agent, information_agent, scheduling_agent, rag_agent (E07),
opt_out_agent (E08), human_handoff, clarify.
Conditional edges route on call outcome, extraction validity, and decision.
Human-handoff interrupt persists to MongoDB (Phase 4 live mode).

In live mode (APP_ENV != mock) the scheduling node commits booking mutations
to PostgreSQL via db.postgres (atomic transactions, idempotency keys, partial
unique index) and the human-handoff node logs decision documents to MongoDB
(decisions collection). In mock mode (default) everything runs against the
in-memory deterministic Scheduler so the 79 offline tests stay hermetic.

When langgraph is not installed, a simple in-process state machine mimics the
graph so all tests run offline without external packages.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from threading import Lock
from typing import Any, Optional
from zoneinfo import ZoneInfo

try:
    from langgraph.graph import END, START, StateGraph

    _HAS_LANGGRAPH = True
except Exception:  # langgraph not installed — mock mode
    _HAS_LANGGRAPH = False

from app.agents.calling_agent import calling_agent as ca_node
from app.agents.calling_agent import route_on_call_outcome
from app.agents.information_agent import information_agent as ia_node
from app.agents.information_agent import route_on_extraction
from app.agents.scheduling_agent import route_on_decision
from app.agents.scheduling_agent import scheduling_agent as sa_node
from app.config import mock_mode
from app.services.booking import Scheduler
from app.services.guardrails import outbound_contact_status, process_opt_out_request
from app.services.retrieval import answer_query
from app.workflow.state import GraphState
from db.mongo import get_mongo

KOLKATA = ZoneInfo("Asia/Kolkata")


# ---------------------------------------------------------------------------
# Live-mode helpers: PostgreSQL-backed scheduling + MongoDB logging
# ---------------------------------------------------------------------------

def _persist_call_response(conn, state: GraphState) -> None:
    """Persist a calling-agent outcome once for the same simulated request."""
    from db.postgres import record_call_response_postgres

    response = state["call_response"]
    key = json.dumps([state.get("session_id"), state.get("idempotency_key")], separators=(",", ":"))
    try:
        saved = record_call_response_postgres(
            conn,
            visit_id=response.get("visit_id"),
            dtmf=response.get("dtmf"),
            outcome=response.get("outcome"),
            raw_input=response.get("raw_input"),
            request_key=key,
        )
        response.update(saved)
    except Exception as exc:  # noqa: BLE001 — unsafe to act without recorded intent
        state["handoff"] = True
        state["handoff_reason"] = f"call response could not be recorded ({type(exc).__name__})"


def _scheduling_postgres(state: GraphState, conn) -> GraphState:
    """Scheduling mutations backed by real PostgreSQL transactions (db.postgres).

    Produces the same state contract as app.agents.scheduling_agent so the
    graph is identical whether backed by the in-memory Scheduler or by
    PostgreSQL: claim/confirm/cancel are atomic, idempotent, and guarded by
    the visits_no_overlap_active partial unique index.
    """
    from db.postgres import (
        cancel_slot_postgres,
        claim_slot_postgres,
        confirm_slot_postgres,
        reschedule_slot_postgres,
    )

    session_id = state.get("session_id", "")
    customer_id = state.get("customer_id")
    call_response = state.get("call_response", {}) or {}
    outcome = call_response.get("outcome")
    technician_id = state.get("technician_id")
    scheduled_at = state.get("scheduled_at")
    idempotency_key = state.get("idempotency_key") or f"sched-{session_id}"
    hold_minutes = state.get("hold_minutes")
    skill_id = state.get("skill_id", "")

    decision: dict[str, Any] = {
        "session_id": session_id,
        "technician_id": technician_id,
        "scheduled_at": scheduled_at.isoformat()
        if isinstance(scheduled_at, datetime)
        else scheduled_at,
        "customer_id": customer_id,
        "slot_status": None,
        "reason": None,
        "handoff": False,
        "handoff_reason": None,
        "alternative_offered": False,
        "waitlist_promoted": False,
    }

    def _as_int(value: Any) -> Optional[int]:
        try:
            return int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None

    tech = _as_int(technician_id)
    cust = _as_int(customer_id)
    skill = _as_int(skill_id)
    original_visit = _as_int(call_response.get("visit_id") or state.get("visit_id"))

    try:
        state["_booking_mutated"] = False
        if outcome == "cancelled":
            if tech is None or scheduled_at is None or cust is None:
                decision["handoff"] = True
                decision["handoff_reason"] = "missing technician, time, or customer"
                decision["reason"] = "insufficient information to cancel"
            else:
                result = cancel_slot_postgres(
                    conn, tech, scheduled_at, idempotency_key,
                    customer_id=cust, skill_id=skill, visit_id=original_visit,
                )
                decision["slot_status"] = result["status"]
                decision["reason"] = result["reason"]
                decision["waitlist_promoted"] = bool(result.get("refill_visit_id"))
                decision["handoff"] = not result["ok"]
                if decision["handoff"]:
                    decision["handoff_reason"] = result["reason"]
                state["_booking_mutated"] = result["ok"] and not result.get("replayed", False)

        elif outcome == "confirmed":
            # Claim or confirm a slot
            if tech is None or scheduled_at is None or cust is None:
                decision["handoff"] = True
                decision["handoff_reason"] = (
                    "cannot confirm — missing technician, time, or customer"
                )
                decision["reason"] = "insufficient info for booking"
            else:
                if original_visit is not None:
                    result = confirm_slot_postgres(
                        conn, tech, scheduled_at, idempotency_key, cust, original_visit,
                    )
                else:
                    result = claim_slot_postgres(
                        conn, tech, scheduled_at, cust, idempotency_key,
                        hold_minutes, reason="customer confirmed via DTMF",
                    )
                decision["slot_status"] = (
                    result.get("status") if result.get("slot_id") else None
                )
                decision["reason"] = result.get("reason") or "no reason"
                state["visit_id"] = result.get("slot_id")
                state["_booking_mutated"] = (
                    result["ok"] and result.get("mutated", True) and not result.get("replayed", False)
                )
                if not result.get("ok"):
                    # Double-booking prevented (E05) — partial unique index
                    # guarantees exactly one active booking per tech/time
                    decision["handoff"] = True
                    decision["handoff_reason"] = result["reason"]

        elif outcome == "reschedule":
            target = state.get("new_scheduled_at")
            if tech is None or cust is None or original_visit is None or scheduled_at is None or target is None:
                decision["handoff"] = True
                decision["reason"] = "original visit and an explicit new time are required"
                decision["handoff_reason"] = decision["reason"]
            else:
                result = reschedule_slot_postgres(
                    conn, tech, scheduled_at, target, cust, original_visit,
                    idempotency_key, skill_id=skill,
                )
                decision.update(
                    slot_status=result["status"], reason=result["reason"],
                    handoff=not result["ok"],
                    handoff_reason=None if result["ok"] else result["reason"],
                    waitlist_promoted=bool(result.get("refill_visit_id")),
                )
                if result["ok"]:
                    state["visit_id"] = result["slot_id"]
                    decision["scheduled_at"] = target.isoformat()
                    state["_booking_mutated"] = not result.get("replayed", False)

        elif outcome in ("invalid", "no_answer"):
            # No booking mutation (E01, E02)
            decision["slot_status"] = "unchanged"
            decision["reason"] = f"outcome={outcome} — no booking mutation"
            decision["handoff"] = False

        else:
            decision["handoff"] = True
            decision["handoff_reason"] = f"unknown call outcome: {outcome}"
            decision["reason"] = "unsafe — cannot schedule without valid outcome"

        # Guardrail: urgent/ambiguous handoff requested by information_agent
        if state.get("handoff") and not decision["handoff"]:
            decision["handoff"] = True
            decision["handoff_reason"] = state.get(
                "handoff_reason", "human review required"
            )

    except Exception as exc:  # noqa: BLE001 — database problems route to handoff
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        decision["handoff"] = True
        decision["handoff_reason"] = (
            f"database error — human review required ({type(exc).__name__})"
        )
        decision["reason"] = "scheduling database error"

    state["decision"] = decision
    state["handoff"] = decision["handoff"]
    state["handoff_reason"] = decision["handoff_reason"]
    state["turn"] = state.get("turn", 0) + 1

    return state


# --- mock-mode node functions (no scheduler needed) --------------------------

def _mock_rag_agent(state: GraphState) -> GraphState:
    q = state.get("rag_query", "")
    sid = state.get("session_id", "")
    lang = state.get("lang")
    out = answer_query(session_id=sid, query=q, lang=lang)
    state["rag_answer"] = out.model_dump() if hasattr(out, "model_dump") else out.__dict__
    state["abstained"] = out.abstained
    state["evidence_ids"] = out.evidence_ids or []
    if out.answer:
        state["error"] = out.answer
    if out.handoff:
        state["handoff"] = True
        state["handoff_reason"] = out.handoff_reason
    state["turn"] = state.get("turn", 0) + 1
    return state


def _mock_opt_out_agent(state: GraphState) -> GraphState:
    return process_opt_out_request(state)


# --- entry routing -----------------------------------------------------------

def _route_entry(state: GraphState) -> str:
    """Decide the first node based on channel and DTMF presence.

    Text input goes straight to Information Agent for extraction.
    Call input always goes to Calling Agent first (to record DTMF or
    no-answer outcome), even when dtmf is None.
    """
    channel = state.get("channel", "call")
    if channel == "text":
        return "information_agent"
    return "calling_agent"


class ShramiiGraph:
    """Wrapper around the LangGraph state graph (or mock state machine).

    Usage:
        graph = ShramiiGraph(scheduler=Scheduler(clock=fixed_clock()))
        result = graph.run(initial_state)

    In live mode (APP_ENV != mock, e.g. APP_ENV=development) the graph opens
    a dedicated PostgreSQL connection per run and the scheduling node writes
    through db.postgres; human-handoff decisions are logged to MongoDB.
    """

    def __init__(self, scheduler: Optional[Scheduler] = None, use_postgres: Optional[bool] = None):
        self.scheduler = scheduler or Scheduler()
        self._use_postgres = (
            not mock_mode()
            if use_postgres is None
            else use_postgres
        )
        self._conn: Any = None
        self._run_lock = Lock()
        self._graph: Any = None
        if _HAS_LANGGRAPH:
            self._build_langgraph()
        elif self._use_postgres:
            raise RuntimeError("LangGraph is required in live mode")

    # ------------------------------------------------------------------ build

    def _build_langgraph(self) -> None:
        builder = StateGraph(GraphState)

        # Node wrappers bind the scheduler instance
        def calling(state: GraphState) -> GraphState:
            result = ca_node(state, self.scheduler)
            if self._conn is not None:
                _persist_call_response(self._conn, result)
            return result

        def information(state: GraphState) -> GraphState:
            return ia_node(state, conn=self._conn)

        def scheduling(state: GraphState) -> GraphState:
            if self._conn is not None:
                return _scheduling_postgres(state, self._conn)
            return sa_node(state, self.scheduler)

        def rag_agent(state: GraphState) -> GraphState:
            q = state.get("rag_query", "")
            sid = state.get("session_id", "")
            lang = state.get("lang")
            out = answer_query(session_id=sid, query=q, lang=lang, conn=self._conn)
            state["rag_answer"] = out.model_dump() if hasattr(out, "model_dump") else out.__dict__
            state["abstained"] = out.abstained
            state["evidence_ids"] = out.evidence_ids or []
            if out.answer:
                state["error"] = out.answer  # surface RAG answer via error field
            if out.handoff:
                state["handoff"] = True
                state["handoff_reason"] = out.handoff_reason
            state["turn"] = state.get("turn", 0) + 1
            return state

        def opt_out_agent(state: GraphState) -> GraphState:
            return process_opt_out_request(state)

        builder.add_node("calling_agent", calling)
        builder.add_node("information_agent", information)
        builder.add_node("scheduling_agent", scheduling)
        builder.add_node("rag_agent", rag_agent)
        builder.add_node("opt_out_agent", opt_out_agent)
        builder.add_node("human_handoff", self._human_handoff_node)
        builder.add_node("clarify", self._clarify_node)

        # Entry routing: text -> information_agent, call with DTMF -> calling_agent
        builder.add_conditional_edges(
            START,
            _route_entry,
            {
                "calling_agent": "calling_agent",
                "information_agent": "information_agent",
            },
        )

        # Conditional edges from calling agent
        builder.add_conditional_edges(
            "calling_agent",
            lambda state: "human_handoff" if state.get("handoff") else route_on_call_outcome(state),
            {
                "information_agent": "information_agent",
                "scheduling_agent": "scheduling_agent",
                "terminal_invalid": END,
                "terminal_no_answer": END,
                "terminal_unknown": END,
                "human_handoff": "human_handoff",
            },
        )

        # Conditional edges from information agent
        builder.add_conditional_edges(
            "information_agent",
            route_on_extraction,
            {
                "scheduling_agent": "scheduling_agent",
                "rag_agent": "rag_agent",
                "opt_out_agent": "opt_out_agent",
                "clarify": "clarify",
                "preview": END,
                "human_handoff": "human_handoff",
            },
        )

        # Conditional edges from scheduling agent
        builder.add_conditional_edges(
            "scheduling_agent",
            route_on_decision,
            {
                "terminal_success": END,
                "terminal_alternative": END,
                "human_handoff": "human_handoff",
            },
        )

        # Terminal nodes
        builder.add_edge("human_handoff", END)
        builder.add_edge("clarify", END)
        builder.add_edge("rag_agent", END)
        builder.add_edge("opt_out_agent", END)

        self._graph = builder.compile()

    # ------------------------------------------------------------------ nodes

    def _human_handoff_node(self, state: GraphState) -> GraphState:
        """Persist handoff to MongoDB decisions (Phase 4 live mode).

        E07/E08 already handled by information_agent (rag_answer / opt_out_processed
        set); do not mark them as a real human handoff.
        """
        if state.get("opt_out_processed") or (
            state.get("rag_answer") is not None and not state.get("handoff")
        ):
            return state
        reason = state.get("handoff_reason", "human review required")
        state["handoff"] = True
        state["handoff_reason"] = reason
        return state

    def _persist_run(self, mongo, state: GraphState) -> None:
        common = {
            "session_id": state["session_id"],
            "created_at": datetime.now(KOLKATA).isoformat(),
        }
        documents = {
            "transcripts": {
                "channel": state.get("channel"),
                "message": state.get("raw_message") or state.get("rag_query"),
                "call_outcome": (state.get("call_response") or {}).get("outcome"),
            },
            "decisions": {
                "handoff": state["handoff"],
                "handoff_reason": state.get("handoff_reason"),
                "decision": state.get("decision"),
                "evidence_ids": state["evidence_ids"],
            },
        }
        if state.get("extracted"):
            documents["extracted_json"] = {"extraction": state["extracted"]}
        state["mongo_document_ids"] = {}
        for collection, document in documents.items():
            try:
                result = mongo[collection].insert_one({**common, **document})
                state["mongo_document_ids"][collection] = str(result.inserted_id)
            except Exception:
                state["mongo_persistence_error"] = f"{collection} write failed"
        state["_handoff_persisted"] = (
            state["handoff"] and "decisions" in state["mongo_document_ids"]
        )

    def _clarify_node(self, state: GraphState) -> GraphState:
        """Clarification node: asks one targeted question, does not guess."""
        q = state.get("_clarification_question", "Could you clarify?")
        state["_clarification_asked"] = q
        state["handoff"] = False
        state["abstained"] = False
        return state

    # ------------------------------------------------------------------ run

    def run(
        self, initial_state: GraphState, config: Optional[dict] = None,
        *, observe: Callable[[str], None] | None = None,
    ) -> GraphState:
        """Run the graph end-to-end. Returns final state."""
        state = dict(initial_state)
        state.setdefault("requested_at", datetime.now(KOLKATA))
        state.setdefault("turn", 0)
        state.setdefault("handoff", False)
        state.setdefault("opt_out", False)
        state.setdefault("evidence_ids", [])
        state.setdefault("abstained", False)
        state.setdefault("error", None)
        state.setdefault("rag_query", "")
        state.setdefault("opt_out_request", False)
        state.setdefault("opt_out_processed", False)

        customer = state.get("customer_id")
        dtmf = (state.get("call_response") or {}).get("dtmf")
        if state.get("channel", "call") == "call" and (customer or dtmf in ("1", "2", "3")):
            status = outbound_contact_status(customer)
            if status != "allowed":
                confirmed = status == "confirmed"
                state["opt_out_processed"] = False
                state["opt_out"] = confirmed
                state["contact_suppressed"] = True
                state["error"] = (
                    "simulated outbound contact suppressed" if confirmed
                    else "Outbound contact blocked: opt-out status could not be confirmed."
                )
                state["_booking_mutated"] = False
                if not confirmed:
                    state["abstained"] = True
                    state["handoff"] = True
                    state["handoff_reason"] = "Customer identity or opt-out status needs staff review."
                return state

        if _HAS_LANGGRAPH and self._graph is not None:
            if self._use_postgres:
                # Dedicated independent PostgreSQL connection for this run
                from db.postgres import get_connection

                mongo = get_mongo()
                with self._run_lock:
                    self._conn = get_connection()
                    try:
                        result = self._graph.invoke(state, config=config)
                        self._persist_run(mongo, result)
                        return result
                    finally:
                        self._conn.close()
                        self._conn = None
            if observe is not None:
                for mode, value in self._graph.stream(state, config=config, stream_mode=["updates", "values"]):
                    if mode == "values":
                        state = value
                    else:
                        for node in value:
                            observe(node)
                return state
            return self._graph.invoke(state, config=config)  # type: ignore[attr-defined]

        # --- mock state machine (offline, no langgraph) --------------------
        if observe is not None:
            raise RuntimeError("LangGraph is required to inspect executed stages")
        # Step 1: entry routing
        route = _route_entry(state)

        if route == "calling_agent":
            state = ca_node(state, self.scheduler)
            route = route_on_call_outcome(state)
            if route in ("terminal_invalid", "terminal_no_answer", "terminal_unknown"):
                return state

        # Step 2: information agent (if routed there)
        if route == "information_agent":
            state = ia_node(state)
            route2 = route_on_extraction(state)
            if route2 == "preview":
                return state
            if route2 == "human_handoff":
                state = self._human_handoff_node(state)
                return state
            if route2 == "clarify":
                state = self._clarify_node(state)
                return state
            if route2 == "rag_agent":
                state = _mock_rag_agent(state)
                return state
            if route2 == "opt_out_agent":
                state = _mock_opt_out_agent(state)
                return state
            # route2 == "scheduling_agent"

        # Step 3: scheduling agent (if reached)
        if route == "scheduling_agent" or route_on_extraction(state) == "scheduling_agent":
            state = sa_node(state, self.scheduler)
            route3 = route_on_decision(state)
            if route3 == "human_handoff":
                state = self._human_handoff_node(state)

        return state


__all__ = ["ShramiiGraph", "route_on_call_outcome", "route_on_extraction", "route_on_decision"]
