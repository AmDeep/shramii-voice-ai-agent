"""Pydantic schemas for API / simulator response envelopes."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class CallResponseOut(BaseModel):
    """Calling agent outcome."""

    session_id: str
    dtmf: Optional[str]
    outcome: Literal["confirmed", "cancelled", "reschedule", "invalid", "no_answer"]
    visit_id: Optional[str] = None
    booking_mutated: bool = False
    reason: Optional[str] = None
    recorded_at: Optional[datetime] = None


class ExtractionOut(BaseModel):
    """Information agent extraction result."""

    session_id: str
    appliance_problem: Optional[str] = None
    address_landmark: Optional[str] = None
    preferred_time: Optional[str] = None
    lang: Optional[Literal["hi", "en", "mixed"]] = None
    abstained: bool = False
    reason: Optional[str] = None
    clarification_question: Optional[str] = None
    handoff: bool = False
    handoff_reason: Optional[str] = None
    evidence_ids: list[str] = Field(default_factory=list)


class DecisionOut(BaseModel):
    """Scheduling agent decision."""

    session_id: str
    technician_id: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    customer_id: Optional[str] = None
    slot_status: Optional[str] = None
    reason: Optional[str] = None
    handoff: bool = False
    handoff_reason: Optional[str] = None
    alternative_offered: bool = False
    waitlist_promoted: bool = False


class RAGAnswerOut(BaseModel):
    """RAG answer with provenance."""

    session_id: str
    answer: Optional[str] = None
    abstained: bool = False
    reason: Optional[str] = None
    evidence_ids: list[str] = Field(default_factory=list)
    handoff: bool = False
    handoff_reason: Optional[str] = None


class OptOutOut(BaseModel):
    """Opt-out confirmation."""

    customer_id: str
    opt_out: bool
    suppressed: bool = True
    reason: Optional[str] = None
