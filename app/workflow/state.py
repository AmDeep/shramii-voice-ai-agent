"""Typed graph state for the LangGraph appointment-assistant workflow.

Every field is typed. Extra keys are rejected by total=False.
Model outputs populate this state only after Pydantic validation —
the state itself never carries untrusted model output into a DB write.
"""

from datetime import date, datetime
from typing import List, Literal, Optional, TypedDict

Lang = Literal["hi", "en", "mixed"]
CallOutcome = Literal["confirmed", "cancelled", "reschedule", "invalid", "no_answer"]


class GraphState(TypedDict, total=False):
    """Shared state carried across the three LangGraph nodes.

    session_id  — unique id for this customer interaction
    channel     — "call" (simulated DTMF) or "text"
    turn        — conversation turn counter
    customer_id — resolved customer (after extraction / lookup)
    visit_id    — resolved visit (after scheduling decision)
    appliance_problem — customer-described fault (validated extraction)
    address_landmark    — landmark-only address (validated extraction)
    preferred_time      — Asia/Kolkata datetime (validated extraction)
    lang                — detected input language
    extracted           — Pydantic-validated extraction dict
    call_response       — DTMF outcome record
    decision            — scheduling recommendation + reason
    handoff             — True => human review required
    handoff_reason      — concise reason for handoff
    opt_out             — customer opted out of simulated contact
    evidence_ids        — RAG provenance IDs retrieved for this turn
    abstained           — True => RAG could not supply evidence
    error               — terminal error message, if any
    """

    session_id: str
    channel: str
    turn: int
    customer_id: Optional[str]
    visit_id: Optional[str]
    appliance_problem: Optional[str]
    address_landmark: Optional[str]
    preferred_time: Optional[datetime]
    lang: Lang
    extracted: dict
    call_response: dict
    decision: dict
    handoff: bool
    handoff_reason: Optional[str]
    opt_out: bool
    contact_suppressed: bool
    evidence_ids: List[str]
    abstained: bool
    error: Optional[str]
    # Scheduling inputs (set by caller, read by scheduling_agent)
    technician_id: Optional[str]
    scheduled_at: Optional[datetime]
    requested_at: datetime
    new_scheduled_at: datetime | None
    preview_only: bool
    voice_input: bool
    known_details: dict[str, str]
    known_preferred_at: datetime | None
    known_day: date | None
    stated_day: date | None
    preferred_at: datetime | None
    idempotency_key: Optional[str]
    hold_minutes: Optional[int]
    location_id: Optional[str]
    skill_id: Optional[str]

    # Raw customer message (text channel) — used by Information Agent extraction
    raw_message: Optional[str]

    # Correction / ambiguity tracking (E03/E04)
    _correction_noted: Optional[bool]
    _clarification_question: Optional[str]
    _clarification_asked: Optional[bool]
    _extraction_result: Optional[dict]

    # Handoff persistence evidence
    _handoff_persisted: Optional[bool]
    mongo_document_ids: dict[str, str]
    mongo_persistence_error: str

    # Booking mutation tracking — True only when Scheduler actually mutated state
    _slots_created: Optional[list[str]]
    _booking_mutated: Optional[bool]

    # RAG query handling (E07) — set when input is a price/cost question
    rag_query: Optional[str]
    rag_answer: Optional[dict]

    # Opt-out request handling (E08) — set when customer opts out of contact
    opt_out_request: Optional[bool]
    opt_out_processed: Optional[bool]
