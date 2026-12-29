"""FastAPI route handlers (Phase 4).

Each handler opens a PostgreSQL connection, runs the mutation inside a
transaction, and returns a plain dict. If PostgreSQL is unavailable, a
ConnectionError is raised — callers (app/api/main.py) translate this to
HTTP 503. No silent fallback to untrusted model output.

For offline mock mode (APP_ENV=mock), handlers fall back to the in-memory
Scheduler so the API can be tested without a live database.
"""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from app.api.booking_validation import booking_request_key, booking_timestamp, visit_identity_for_backend

from app.services.booking import (
    Scheduler,
)
from app.services.booking import (
    claim_slot_module as mem_claim_slot,
)
from db.postgres import (
    cancel_slot_postgres,
    claim_slot_postgres,
    confirm_slot_postgres,
    get_connection,
    record_call_response_postgres,
    reschedule_slot_postgres,
)

KOLKATA = ZoneInfo("Asia/Kolkata")
_mock_scheduler = Scheduler()


def _use_postgres() -> bool:
    """Decide whether to route writes to PostgreSQL or the in-memory mock."""
    from app.config import mock_mode

    return not mock_mode()


def _pg_conn():
    """Open a connection to the already provisioned booking database."""
    try:
        return get_connection()
    except ConnectionError:
        return None


# --- call response ----------------------------------------------------------

def record_call_response(
    visit_id: Optional[int],
    dtmf: Optional[str],
    outcome: str,
    raw_input: Optional[str] = None,
) -> dict:
    if _use_postgres():
        conn = _pg_conn()
        if conn is None:
            raise ConnectionError("PostgreSQL unavailable and APP_ENV != mock")
        try:
            return record_call_response_postgres(conn, visit_id, dtmf, outcome, raw_input)
        finally:
            conn.close()
    # Mock mode: record in-memory only (no mutation)
    return {
        "response_id": None,
        "recorded_at": datetime.now(KOLKATA).isoformat(),
        "note": "mock mode — persisted in memory only",
    }


# --- booking claim ----------------------------------------------------------

def claim_slot(
    technician_id: int,
    scheduled_at: str | datetime,
    customer_id: int,
    idempotency_key: str,
    hold_minutes: Optional[int] = None,
    reason: Optional[str] = None,
) -> dict:
    scheduled_at = booking_timestamp(scheduled_at)
    idempotency_key = booking_request_key(idempotency_key)
    if _use_postgres():
        conn = _pg_conn()
        if conn is None:
            raise ConnectionError("PostgreSQL unavailable and APP_ENV != mock")
        try:
            return claim_slot_postgres(
                conn, technician_id, scheduled_at, customer_id,
                idempotency_key, hold_minutes, reason,
            )
        finally:
            conn.close()

    # Mock mode: in-memory Scheduler
    result = mem_claim_slot(
        scheduler=_mock_scheduler,
        technician_id=str(technician_id),
        scheduled_at=scheduled_at,
        customer_id=str(customer_id),
        idempotency_key=idempotency_key,
        hold_minutes=hold_minutes,
        reason=reason,
    )
    return {
        "ok": result.ok,
        "slot_id": result.slot.slot_id if result.slot else None,
        "status": result.slot.status if result.slot else None,
        "reason": result.reason,
    }


# --- booking confirm --------------------------------------------------------

def confirm_slot(
    technician_id: int,
    scheduled_at: str | datetime,
    idempotency_key: str,
    customer_id: Optional[int] = None,
    hold_visit_id: int | str | None = None,
) -> dict:
    scheduled_at = booking_timestamp(scheduled_at)
    idempotency_key = booking_request_key(idempotency_key)
    live = _use_postgres()
    hold_visit_id = visit_identity_for_backend(hold_visit_id, live=live)
    if live:
        conn = _pg_conn()
        if conn is None:
            raise ConnectionError("PostgreSQL unavailable and APP_ENV != mock")
        try:
            return confirm_slot_postgres(
                conn, technician_id, scheduled_at, idempotency_key, customer_id,
                hold_visit_id,
            )
        finally:
            conn.close()

    result = _mock_scheduler.confirm_slot(
        technician_id=str(technician_id),
        scheduled_at=scheduled_at,
        idempotency_key=idempotency_key,
        customer_id=str(customer_id) if customer_id else None,
        hold_visit_id=str(hold_visit_id) if hold_visit_id is not None else None,
    )
    return {
        "ok": result.ok,
        "slot_id": result.slot.slot_id if result.slot else None,
        "status": result.slot.status if result.slot else None,
        "reason": result.reason,
    }


# --- booking cancel ---------------------------------------------------------

def cancel_slot(
    technician_id: int,
    scheduled_at: str | datetime,
    idempotency_key: str,
    *,
    customer_id: Optional[int] = None,
    skill_id: Optional[int] = None,
    visit_id: int | str | None = None,
) -> dict:
    scheduled_at = booking_timestamp(scheduled_at)
    idempotency_key = booking_request_key(idempotency_key)
    live = _use_postgres()
    visit_id = visit_identity_for_backend(visit_id, live=live, optional=True)
    if live:
        conn = _pg_conn()
        if conn is None:
            raise ConnectionError("PostgreSQL unavailable and APP_ENV != mock")
        try:
            return cancel_slot_postgres(
                conn, technician_id, scheduled_at, idempotency_key,
                customer_id=customer_id, skill_id=skill_id,
                visit_id=visit_id,
            )
        finally:
            conn.close()

    result = _mock_scheduler.cancel_slot(
        technician_id=str(technician_id),
        scheduled_at=scheduled_at,
        idempotency_key=idempotency_key,
        customer_id=str(customer_id) if customer_id is not None else None,
        visit_id=str(visit_id) if visit_id is not None else None,
    )
    return {
        "ok": result.ok,
        "slot_id": result.slot.slot_id if result.slot else None,
        "status": result.slot.status if result.slot else None,
        "reason": result.reason,
    }


def reschedule_slot(
    technician_id: int, scheduled_at: str | datetime, new_scheduled_at: str | datetime,
    customer_id: int, visit_id: int | str, idempotency_key: str, skill_id: int | None = None,
) -> dict:
    scheduled_at = booking_timestamp(scheduled_at)
    new_scheduled_at = booking_timestamp(new_scheduled_at)
    idempotency_key = booking_request_key(idempotency_key)
    live = _use_postgres()
    visit_id = visit_identity_for_backend(visit_id, live=live)
    if live:
        with closing(get_connection()) as conn:
            return reschedule_slot_postgres(
                conn, technician_id, scheduled_at, new_scheduled_at,
                customer_id, visit_id, idempotency_key, skill_id=skill_id,
            )
    result = _mock_scheduler.reschedule_slot(
        str(technician_id), scheduled_at, new_scheduled_at,
        str(customer_id), str(visit_id), idempotency_key,
    )
    return {
        "ok": result.ok, "slot_id": result.slot.slot_id if result.slot else None,
        "status": result.slot.status if result.slot else None,
        "reason": result.reason, "replayed": result.replayed,
    }


# --- tomorrow's schedule ----------------------------------------------------

def get_tomorrow_schedule(
    technician_id: Optional[int] = None,
) -> dict:
    """Return tomorrow's stored visit records, ordered by technician/time."""
    live = _use_postgres()
    now = datetime.now(KOLKATA) if live else _mock_scheduler.clock().astimezone(KOLKATA)
    base = now.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = base + timedelta(days=1)

    if live:
        conn = _pg_conn()
        if conn is None:
            raise ConnectionError("PostgreSQL unavailable and APP_ENV != mock")
        try:
            with conn.cursor() as cur:
                if technician_id is not None:
                    cur.execute(
                        """
                        SELECT id, customer_id, technician_id, scheduled_at, status, reason
                        FROM visits
                        WHERE scheduled_at >= %s AND scheduled_at < %s
                          AND technician_id = %s
                        ORDER BY scheduled_at
                        """,
                        (tomorrow, tomorrow + timedelta(days=1), technician_id),
                    )
                else:
                    cur.execute(
                        """
                        SELECT id, customer_id, technician_id, scheduled_at, status, reason
                        FROM visits
                        WHERE scheduled_at >= %s AND scheduled_at < %s
                        ORDER BY technician_id, scheduled_at
                        """,
                        (tomorrow, tomorrow + timedelta(days=1)),
                    )
                rows = cur.fetchall()
            return {
                "date": tomorrow.date().isoformat(),
                "timezone": "Asia/Kolkata",
                "visits": [
                    {
                        "id": r[0],
                        "customer_id": r[1],
                        "technician_id": r[2],
                        "scheduled_at": r[3].isoformat() if r[3] else None,
                        "status": r[4],
                        "reason": r[5],
                    }
                    for r in rows
                ],
            }
        finally:
            conn.close()

    # Only the standalone booking API's scheduler; reviewer sessions own
    # separate schedulers. Stored statuses are returned as-is, just like SQL.
    end = tomorrow + timedelta(days=1)
    visits = [
        {
            "id": slot.slot_id,
            "customer_id": int(slot.customer_id) if slot.customer_id is not None else None,
            "technician_id": int(slot.technician_id),
            "scheduled_at": slot.scheduled_at.astimezone(KOLKATA).isoformat(),
            "status": slot.status,
            "reason": slot.reason,
        }
        for slot in sorted(
            _mock_scheduler.snapshot_slots(),
            key=lambda item: (int(item.technician_id), item.scheduled_at),
        )
        if tomorrow <= slot.scheduled_at < end
        and (technician_id is None or int(slot.technician_id) == technician_id)
    ]
    return {
        "date": tomorrow.date().isoformat(),
        "timezone": "Asia/Kolkata",
        "visits": visits,
    }


# --- opt-out ----------------------------------------------------------------

def record_opt_out(
    customer_id: int,
    reason: Optional[str] = None,
) -> dict:
    """Record a customer opt-out. In mock mode, persists to the in-memory
    OptOutStore (app.services.guardrails)."""
    from app.services.guardrails import record_opt_out as guard_record_opt_out

    return guard_record_opt_out(customer_id=str(customer_id), reason=reason).model_dump()


def health_check() -> dict:
    from db.mongo import get_mongo
    from db.postgres import verify_connection

    if not _use_postgres():
        return {"mode": "mock", "ok": True}
    postgres = verify_connection()["connected"]
    try:
        mongo = get_mongo().ping()
    except ConnectionError:
        mongo = False
    return {"mode": "live", "ok": postgres and mongo, "postgres": postgres, "mongo": mongo}
