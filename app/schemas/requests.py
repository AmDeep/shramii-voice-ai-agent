"""Pydantic schemas for API / simulator request bodies."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class SimulateCallRequest(BaseModel):
    """Text-simulated inbound call with DTMF input."""

    session_id: str = Field(..., min_length=1)
    dtmf: Optional[str] = Field(None, description="'1'=confirm, '2'=cancel, '3'=reschedule, other=invalid")
    customer_id: Optional[str] = None
    visit_id: Optional[str] = None
    idempotency_key: Optional[str] = Field(None, description="Idempotency key for safe retries")


class ExtractRequest(BaseModel):
    """Bilingual text input for Information Agent extraction."""

    session_id: str = Field(..., min_length=1)
    input_text: str = Field(..., min_length=1, description="Hindi or English customer message")
    lang: Optional[Literal["hi", "en", "mixed"]] = Field(None, description="Optional language hint")


class ScheduleDecideRequest(BaseModel):
    """Scheduling decision request."""

    session_id: str = Field(..., min_length=1)
    technician_id: str = Field(..., min_length=1)
    scheduled_at: datetime  # Asia/Kolkata-aware
    customer_id: str = Field(..., min_length=1)
    idempotency_key: str = Field(..., min_length=1, description="Idempotency key for safe retries")
    hold_minutes: Optional[int] = Field(None, description="Optional bounded hold TTL in minutes")


class OptOutRequest(BaseModel):
    """Opt-out request (E08)."""

    customer_id: str = Field(..., min_length=1)
    reason: Optional[str] = Field(None, description="Customer-stated reason for opt-out")


class RAGQueryRequest(BaseModel):
    """RAG query for FAQ/price information."""

    session_id: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1, description="Customer question (Hindi or English)")
    lang: Optional[Literal["hi", "en", "mixed"]] = None
