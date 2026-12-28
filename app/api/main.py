"""FastAPI application entry point (Phase 4).

Thin API layer over the deterministic scheduler. All booking mutations go
through PostgreSQL transactions (db/postgres.py); the in-memory Scheduler
remains available for offline mock mode.

Endpoints:
    POST   /call/record          — record a DTMF call outcome
    POST   /booking/claim        — claim a slot (confirm or hold)
    POST   /booking/confirm      — confirm a held slot
    POST   /booking/cancel       — cancel a booking
    GET    /schedule/tomorrow    — tomorrow's schedule by technician
    POST   /opt-out              — record customer opt-out
    GET    /health               — health check (DB connectivity)
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, Field

from app.api.routes import (
    cancel_slot,
    claim_slot,
    confirm_slot,
    get_tomorrow_schedule,
    health_check,
    record_call_response,
    record_opt_out,
    reschedule_slot,
)
from app.ui.reviewer import router as reviewer_router

app = FastAPI(title="Shramii — Home Appliance Repair Booking API", version="0.1.0")
app.include_router(reviewer_router)


class CallResponseIn(BaseModel):
    visit_id: int | None = None
    dtmf: str | None = None
    outcome: str
    raw_input: str | None = None


class ClaimSlotIn(BaseModel):
    technician_id: int
    scheduled_at: str  # ISO 8601, Asia/Kolkata
    customer_id: int
    idempotency_key: str
    hold_minutes: int | None = None
    reason: str | None = None


class ConfirmSlotIn(BaseModel):
    technician_id: int
    scheduled_at: str
    idempotency_key: str
    customer_id: int
    hold_visit_id: int | str


class CancelSlotIn(BaseModel):
    technician_id: int
    scheduled_at: str
    idempotency_key: str
    customer_id: int
    skill_id: int | None = None
    visit_id: int | str | None = None


class RescheduleSlotIn(BaseModel):
    technician_id: int
    scheduled_at: AwareDatetime
    new_scheduled_at: AwareDatetime
    customer_id: int
    visit_id: str | int
    idempotency_key: str = Field(min_length=1)
    skill_id: int | None = None


class OptOutIn(BaseModel):
    customer_id: int
    reason: str | None = None


@app.post("/call/record")
def api_record_call_response(payload: CallResponseIn):
    try:
        return record_call_response(
            visit_id=payload.visit_id,
            dtmf=payload.dtmf,
            outcome=payload.outcome,
            raw_input=payload.raw_input,
        )
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/booking/claim")
def api_claim_slot(payload: ClaimSlotIn):
    try:
        return claim_slot(
            technician_id=payload.technician_id,
            scheduled_at=payload.scheduled_at,
            customer_id=payload.customer_id,
            idempotency_key=payload.idempotency_key,
            hold_minutes=payload.hold_minutes,
            reason=payload.reason,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/booking/confirm")
def api_confirm_slot(payload: ConfirmSlotIn):
    try:
        return confirm_slot(
            technician_id=payload.technician_id,
            scheduled_at=payload.scheduled_at,
            idempotency_key=payload.idempotency_key,
            customer_id=payload.customer_id,
            hold_visit_id=payload.hold_visit_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/booking/cancel")
def api_cancel_slot(payload: CancelSlotIn):
    try:
        return cancel_slot(
            technician_id=payload.technician_id,
            scheduled_at=payload.scheduled_at,
            idempotency_key=payload.idempotency_key,
            customer_id=payload.customer_id,
            skill_id=payload.skill_id,
            visit_id=payload.visit_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/booking/reschedule")
def api_reschedule_slot(payload: RescheduleSlotIn):
    try:
        return reschedule_slot(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/schedule/tomorrow")
def api_tomorrow_schedule(
    technician_id: int | None = Query(None, description="Filter by technician"),
):
    try:
        return get_tomorrow_schedule(technician_id=technician_id)
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/opt-out")
def api_opt_out(payload: OptOutIn):
    try:
        return record_opt_out(customer_id=payload.customer_id, reason=payload.reason)
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/health")
def api_health():
    return health_check()
